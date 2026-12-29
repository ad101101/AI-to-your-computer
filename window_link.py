"""
The line between Steward and his window.

app.py (the window) starts steward.py in the background and talks to it through this file:
- Steward -> window: what he says, what he heard, what he's doing (as small JSON messages).
- window -> Steward: what you typed, the Yes and No buttons, Stop, the microphone and ding switches,
  which chats to delete, and whether the window is closed to just the icon.

When Steward runs in a terminal instead, `active` stays False and everything here does nothing.
"""
import collections
import contextlib
import json
import os
import sys
import threading
import time

MARK = "\x1e"  # starts a message for the window; every other line is just the log

active = False
muted = threading.Event()  # the microphone is switched off in the window
mic_stop = threading.Event()  # switching the microphone off stopped what he was doing, and he says so himself
on_opened = None  # steward.py sets this: you opened his window again after closing it
on_mic = None  # steward.py sets this: says that the microphone is on or off
_mic_switched = 0  # how many times, see _switch_mic()
hush = threading.Event()  # you typed or pressed something while he was talking: stop talking

called_until = 0.0  # see just_called()
put_away = False  # his window is closed and only the icon is left

_cond = threading.Condition()
_typed = collections.deque()  # typed in the window, not dealt with yet
_later = []  # typed during a job, but not about that job
_question = 0  # number of the question on the screen now, 0 = none
_questions = 0
_level_sent = 0.0
_timers_shown = []
_asked = 0  # number of the last thing ask_window() asked
_replies = {}
on_delete_chats = lambda keys: None  # steward.py fills this in: you pressed Delete in History (keys None = all)
now = ""  # what he's doing, see status()


def send(kind: str, **data):
    if active:
        sys.stdout.write(MARK + json.dumps({"kind": kind, **data}) + "\n")
        sys.stdout.flush()


def status(doing: str):
    """Tell the window what he's doing: "listening", "thinking" or "speaking"."""
    global now
    now = doing
    send("status", now=doing)


def show_timers():
    """Pass the running timers to the window when they change. timers.py calls this a few times a second."""
    global _timers_shown
    import timers
    running = [{"label": t["label"], "ends": t["ends"]} for t in timers.snapshot()]
    if running != _timers_shown:
        _timers_shown = running
        send("timers", running=running)


def ask_window(kind: str, wait: float = 2.0, **data):
    """Ask the window to do something and wait until it has. Returns its reply (a dict), or None if none came."""
    global _asked
    if not active:
        return None
    with _cond:
        _asked += 1
        number = _asked
        _replies.clear()
    send(kind, number=number, **data)
    with _cond:
        _cond.wait_for(lambda: number in _replies, wait)
        return _replies.pop(number, None)


def level(value: float):
    """How loud the sound is (0 to 1), so the crest in the window moves with it."""
    global _level_sent
    if active and time.time() - _level_sent > 0.08:
        _level_sent = time.time()
        send("level", value=round(min(1.0, max(0.0, float(value))), 2))


# ---------------------------------------------------- what comes from the window ---

def start(on_stop):
    """Start listening to the window. on_stop is called, with the reason, when you stop him."""
    global active
    active = True
    # Keep the line to the window to ourselves. Otherwise programs Steward starts share it, and
    # PowerShell waits forever for more to come out of it.
    ours = os.fdopen(os.dup(0), encoding="utf-8", errors="replace")
    nothing = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nothing, 0)
    os.close(nothing)
    if os.name == "nt":
        import ctypes
        import msvcrt
        ctypes.windll.kernel32.SetStdHandle(-10, ctypes.c_void_p(msvcrt.get_osfhandle(0)))
    threading.Thread(target=_read, args=(ours, on_stop), daemon=True).start()


def just_called() -> bool:
    """Did you bring up his window a moment ago (Ctrl+Shift+G)? Then what you say next is for him."""
    return time.time() < called_until


def _read(lines, on_stop):
    global called_until, put_away
    for line in lines:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        kind = message.get("kind")
        if kind == "typed":
            _add(str(message.get("text", "")).strip())
        elif kind == "answer":
            # Only counts while that very question is still open, so a late click can't answer the next one.
            with _cond:
                fits = _question and message.get("question") == _question
            if fits:
                _add("yes" if message.get("yes") is True else "no")
        elif kind == "reply":
            with _cond:
                _replies[message.get("number")] = message
                _cond.notify_all()
        elif kind == "stop":
            on_stop("you pressed Stop")
        elif kind == "called":
            called_until = time.time() + 20
            if message.get("back") is True and on_opened:
                on_opened()
        elif kind == "put_away":
            put_away = message.get("on") is True
            if put_away:
                called_until = 0.0
        elif kind == "mic":
            _switch_mic(message.get("on") is True, on_stop)
        elif kind == "delete_chats":
            on_delete_chats(message.get("keys"))
        elif kind == "turn_sound":
            import turn_sound
            turn_sound.use(message.get("on") is True)
        elif kind == "quit":
            break
    os._exit(0)  # the window is gone, so there's nobody to talk to


def _switch_mic(on, on_stop):
    """The microphone button. Off also stops what he's doing. Either way he says so, in the background."""
    global _mic_switched
    _mic_switched += 1
    number = _mic_switched
    if on:
        muted.clear()
    else:
        muted.set()  # first, so he can't start listening again in between
        mic_stop.set()
        on_stop("you switched the microphone off")
    if on_mic:
        # Pressed again before he got round to it? Then only the last one is worth saying.
        threading.Thread(target=on_mic, args=(on, lambda: number == _mic_switched), daemon=True).start()


def _add(text):
    if text:
        with _cond:
            _typed.append(text)
            hush.set()
            _cond.notify_all()


def next_typed():
    """The next thing typed in the window, or None. Never waits."""
    with _cond:
        return _typed.popleft() if _typed else None


def asking() -> bool:
    """Is a yes/no question on the screen?"""
    return bool(_question)


def typed_waiting() -> bool:
    """Has something been typed that nobody has dealt with yet?"""
    with _cond:
        return bool(_typed)


def wait_typed(timeout=None, give_up=lambda: False):
    """Wait for something typed in the window. None if there was nothing in time, or give_up() said so."""
    end = None if timeout is None else time.time() + timeout
    while not give_up() and (end is None or time.time() < end):
        with _cond:
            if not _typed:
                _cond.wait(0.1)
            if _typed:
                return _typed.popleft()
    return None


def keep_for_later(text: str):
    """Typed while he was busy on the screen, but not about that: answer it when the job is done."""
    _later.append(text)


def job_done():
    with _cond:
        _typed.extendleft(reversed(_later))
        _later.clear()


@contextlib.contextmanager
def question(text: str):
    """Show a yes/no question with buttons while Steward waits for the answer.
    Anything typed before the question is set aside: it can't be the answer to it."""
    global _question, _questions
    if not active:
        yield
        return
    with _cond:
        before = list(_typed)
        _typed.clear()
        _questions += 1
        _question = _questions
    send("question", number=_question, text=text)
    try:
        yield
    finally:
        with _cond:
            _question = 0
            _typed.extendleft(reversed(before))
        send("question_over")
