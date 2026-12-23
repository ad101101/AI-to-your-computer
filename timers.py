"""
Steward's timers: "set a timer for 10 minutes", "how long is left?", "cancel the timer".

Timers run on this computer, so they're free and need no internet. They only run while
Steward is open. The panic stop silences a timer that's going off, but the others keep running.
"""
import re
import threading
import time

LONGEST = 24 * 3600  # seconds

_lock = threading.Lock()
_timers = []  # running timers, soonest first
_watcher = None

# steward.py sets this to a function that plays a chime and says the text out loud.
announce = print
# Called a few times a second while timers run, so the time left can be shown (see countdown.py).
on_tick = lambda: None


class Timer:
    def __init__(self, seconds, label=""):
        self.seconds, self.label = seconds, label
        self.ends = time.time() + seconds

    @property
    def name(self):
        """e.g. "10 minute timer" or "10 minute timer (pasta)"."""
        return f"{in_words(self.seconds, one=True)} timer" + (f" ({self.label})" if self.label else "")


def in_words(seconds, one=False):
    """90 -> "1 minute and 30 seconds". With one=True, for in front of a word: "10 minute"."""
    seconds = max(1, round(seconds))
    parts = [(seconds // 3600, "hour"), (seconds % 3600 // 60, "minute"), (seconds % 60, "second")]
    said = [f"{n} {unit}{'s' if n != 1 and not one else ''}" for n, unit in parts if n]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


# ------------------------------------------------------------ the tools ---

def set_timer(hours=0, minutes=0, seconds=0, label=""):
    global _watcher
    total = float(hours) * 3600 + float(minutes) * 60 + float(seconds)
    if not total > 0:
        return "No time was given. Ask the user how long the timer should be."
    if total > LONGEST:
        return "That's too long: a timer can be 24 hours at most."
    timer = Timer(max(1, round(total)), str(label).strip(" .!?,"))
    with _lock:
        _timers.append(timer)
        _timers.sort(key=lambda t: t.ends)
        if _watcher is None:
            _watcher = threading.Thread(target=_watch, daemon=True)
            _watcher.start()
    return f"Timer set for {in_words(timer.seconds)}" + (f": {timer.label}." if timer.label else ".")


def check_timers():
    now = time.time()
    with _lock:
        left = [(t.name, t.ends - now) for t in _timers]
    if not left:
        return "No timers are running."
    if len(left) == 1:
        return f"{in_words(left[0][1])} left on your {left[0][0]}."
    return f"{len(left)} timers are running. " + " ".join(f"{in_words(s)} left on the {name}." for name, s in left)


def cancel_timer(which=""):
    which = _plain(str(which))
    with _lock:
        if not _timers:
            return "No timers are running."
        if which in ("all", "both", "every", "everything"):
            chosen = list(_timers)
        elif which:
            which = re.sub(r"^(?:the|my) | (?:timer|one)$", "", which)
            length = parse_duration(which)
            chosen = [t for t in _timers if (length and t.seconds == length)
                      or (t.label and re.search(rf"\b{re.escape(which)}\b", _plain(t.label)))]
        else:
            chosen = list(_timers)
        if len(chosen) != 1 and which not in ("all", "both", "every", "everything"):
            names = ", ".join(t.name for t in chosen or _timers)
            return f"Nothing was cancelled, because it isn't clear which timer is meant. Running: {names}."
        for t in chosen:
            _timers.remove(t)
    return f"Cancelled your {chosen[0].name}." if len(chosen) == 1 else f"Cancelled all {len(chosen)} timers."


def snapshot() -> list:
    """The running timers, soonest first, for anything that wants to show them:
    [{"label": "pasta", "seconds": 600, "ends": 1767225600.0, "left": 581.2}, ...] ("ends" is a time.time())"""
    now = time.time()
    with _lock:
        return [{"label": t.label, "seconds": t.seconds, "ends": t.ends, "left": max(0.0, t.ends - now)} for t in _timers]


def _watch():
    """Runs in the background and announces each timer when its time is up."""
    while True:
        time.sleep(0.2)
        now = time.time()
        with _lock:
            done = [t for t in _timers if t.ends <= now]
            _timers[:] = [t for t in _timers if t.ends > now]
        try:
            on_tick()
        except Exception:
            pass  # not being able to draw the countdown mustn't stop the timers
        for t in done:
            text = f"Time's up, sir. Your {in_words(t.seconds, one=True)} timer has finished"
            if now - t.ends > 60:  # the computer was asleep
                text += f", {in_words((now - t.ends) // 60 * 60)} ago"
            text += f": {t.label}." if t.label else "."
            try:
                announce(text)
            except Exception as e:  # a sound problem mustn't stop the other timers
                print(f"\n[timer] {text} (Couldn't say it out loud: {type(e).__name__}: {e})")


# ------------------------------------------- understanding without the AI ---
# Simple timer requests are done right away: quicker, and they don't use up the free AI limits.

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
_TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_UNIT = r"(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)"
_LENGTH = rf"\d+(?:\.\d+)? {_UNIT}(?: (?:and )?\d+(?:\.\d+)? {_UNIT})*"


def _plain(text: str) -> str:
    """Lower case, no punctuation, numbers as digits: "Half an hour!" -> "30 minutes"."""
    t = text.lower().replace("\u2019", "'")
    t = re.sub(r"(?<!\d)\.|\.(?!\d)|[^\w\s.']", " ", t)
    t = re.sub(r"(\d)(?=[a-z])", r"\1 ", t)  # "10min"
    t = re.sub(rf"\b({'|'.join(_TENS)})(?:\s+({'|'.join(_ONES[1:10])}))?\b",
               lambda m: str(_TENS[m[1]] + (_ONES.index(m[2]) if m[2] else 0)), t)
    t = re.sub(rf"\b({'|'.join(_ONES)})\b", lambda m: str(_ONES.index(m[1])), t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\b(?:3 quarters of an|3 quarter) hour\b", "45 minutes", t)
    t = re.sub(r"\b(?:a )?quarter (?:of an )?hour\b", "15 minutes", t)
    t = re.sub(r"\b(?:a )?half (?:an |a )?hour\b", "30 minutes", t)
    t = re.sub(r"\b(?:a )?half (?:a )?minute\b", "30 seconds", t)
    t = re.sub(rf"\b(\d+) and a half ({_UNIT})\b", r"\1.5 \2", t)
    t = re.sub(rf"\b(?:an?|(\d+)) ({_UNIT}) and a half\b", lambda m: f"{m[1] or 1}.5 {m[2]}", t)
    return re.sub(rf"\ban? ({_UNIT})\b", r"1 \1", t)


def parse_duration(text: str):
    """"an hour and 10 minutes" -> 4200. None if the text isn't just a length of time."""
    t = _plain(text)
    if not re.fullmatch(_LENGTH, t):
        return None
    size = {"h": 3600, "m": 60, "s": 1}
    return round(sum(float(n) * size[unit] for n, unit in re.findall(r"(\d+(?:\.\d+)?) ([hms])", t)))


_START = (r"(?:(?:hey|ok|okay|and|now|also|please|can you|could you|would you|will you|i need|i want|i'd like|"
          r"i want you to|i need you to|go ahead and) )*")
_MAKE = r"(?:(?:set|start|make|create|put|begin|give me|do|run|add|have) (?:up |on )?(?:me )?)?(?:an? |another |the |my |1 )?(?:new )?"
_END = r"(?: from now)?(?: for me)?(?: please)?"
_SET = [re.compile(_START + p + _END) for p in (
    rf"{_MAKE}(?P<label>(?!(?:to|for|in|on|at)\b)[a-z']+ )?timer (?:for |of |to |in )?(?P<time>{_LENGTH})(?: (?:for|to) (?P<label2>.+?))?",
    rf"{_MAKE}(?P<time>{_LENGTH}) (?P<label>[a-z']+ )?timer(?: (?:for|to) (?P<label2>.+?))?",
    rf"{_MAKE}timer for (?:the |my )?(?P<label>[a-z' ]+?) for (?P<time>{_LENGTH})",
    rf"remind me (?:in|after) (?P<time>{_LENGTH}) (?:to|about|that) (?P<label>.+?)",
    rf"remind me (?:to|about|that) (?P<label>.+?) in (?P<time>{_LENGTH})",
)]
_CHECK = re.compile(
    _START + r"(?:(?:check|show me|list|what are|tell me about) (?:on )?(?:the |my |all )*timers?"
    r"|(?:tell me )?how (?:much (?:time|longer)|long|many minutes)(?: is| do i have| have i got| does it have)?(?: left| remaining| to go)?"
    r" (?:on|for|in|until|till|before) (?:the |my |that )?timers?(?: is| ends| finishes| goes off)*(?: left| up| done| over)?"
    r"|(?:do i have|are there|is there) (?:any |an? )?timers?(?: running| on| set| going)*"
    r"|(?:what|which) timers? (?:do i have|are|is)(?: running| on| set| going)*"
    r"|(?:how's|how is|what's|where's) (?:the |my )timer(?: at| doing)?)(?: right now| now)?" + _END)
_CANCEL = re.compile(_START + r"(?:cancel|stop|delete|remove|clear|end|turn off|switch off|kill|forget) "
                     r"(?P<all>all |both |every )?(?:of )?(?:the |my |that |this )?(?P<which>.+? )?timers?" + _END)
# With a timer running, "how much time is left?" can only mean that.
_TIME_LEFT = re.compile(_START + r"(?:tell me )?how (?:much (?:time|longer)|long|many minutes)(?: is| do i have| have i got)?"
                        r"(?: there)? (?:left|remaining|to go)(?: now)?" + _END)
# A second job in the same sentence ("... and open YouTube"), or a clock time: the AI's job.
_MORE = re.compile(r"\b(?:and|then|also) (?:then |also |please )?(?:open|play|set|start|tell|search|find|write|turn|close|show|"
                   r"remind|pause|send|make|launch|put|cancel|stop|mute)\b")


def understand(cmd: str):
    """What a simple timer request asks for, as (tool, inputs). None if it isn't one."""
    t = _plain(cmd)
    if _MORE.search(t):
        return None
    for pattern in _SET:
        m = pattern.fullmatch(t)
        if m:
            found = m.groupdict()
            label = (found.get("label2") or found.get("label") or "").strip()
            if re.search(_LENGTH, label):
                return None  # two times in one request
            return "set_timer", {"seconds": parse_duration(found["time"]), "label": re.sub(r"^(?:the|my) ", "", label)}
    if _CHECK.fullmatch(t) or (_TIME_LEFT.fullmatch(t) and snapshot()):
        return "check_timers", {}
    m = _CANCEL.fullmatch(t)
    if m:
        which = "all" if m["all"] else (m["which"] or "").strip()
        return "cancel_timer", {"which": which}
    return None
