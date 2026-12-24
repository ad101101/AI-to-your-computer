"""
Fast clicks. "Click Begin Descent" is done in about a second, without sending a picture to an AI.

Windows itself can say which buttons a window has, and it can read the words on the screen. Steward
looks for the name you said in those, and clicks it. If he can't find it, or it's there more than
once, the slower way in screen.py takes over: an AI looks at the screen.

The reading is done by screen_reader.ps1, which stays open so that every click is quick. Windows only.
"""
import difflib
import json
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import safety
import window_link

READER = Path(__file__).resolve().parent / "screen_reader.ps1"


# ------------------------------------------------------------------ what was asked ---

_CLICK = re.compile(
    r"^(?:(?:please|can you|could you|will you|would you|i want you to|i need you to|just|now|and|then|okay|ok|no|yes) )*"
    r"(?P<how>double[- ]click|right[- ]click|click|press|tap|hit|select|push)(?: on)?(?: the| that says| where it says)* "
    r"(?P<name>.+?)"
    r"(?: (?:button|link|tab|icon|option|menu|tile|text))?(?: (?:on|in) (?:the|this|my) (?:screen|page|website|game|app|window))?"
    r"(?: for me)?(?: please| now)*$", re.I)
# Things only the AI can work out: "it", "the second video", "the blue one", or a job with more steps.
_VAGUE = re.compile(r"^(?:it|that|this|there|here|them|one|ok button|something|anything)$|\b(?:first|second|third|fourth|fifth|last|next one|"
                    r"top|bottom|left|right|middle|other|one|ones)\b|\b(?:and|then|until|every|all|times|while)\b", re.I)
_KEYS = {"enter", "return", "escape", "esc", "space", "spacebar", "space bar", "tab", "delete", "backspace", "shift", "control", "ctrl", "alt",
         "windows", "up", "down", "home", "end", "page up", "page down", "print screen", "caps lock", "arrow", "any key"}


def understand(cmd: str):
    """(kind of click, name) if this is a simple "click Begin Descent", else None."""
    text = re.sub(r"\s+", " ", cmd).strip(" .!?,")
    m = _CLICK.match(re.sub(r",", "", text))
    if not m:
        return None
    name = m.group("name").strip(" \"'\u201c\u201d")
    how = m.group("how").lower().replace("-", " ")
    plain = name.lower()
    if len(name.split()) > 7 or _VAGUE.search(plain) or not _letters(name):
        return None
    if how in ("press", "hit", "tap", "push") and (
            plain in _KEYS or re.search(r"\b(?:key|keys|arrow)$|\+|^(?:ctrl|control|alt|shift|windows|command|f\d+)\b", plain) or len(plain) == 1):
        return None  # that's the keyboard
    return ({"double click": "double_click", "right click": "right_click"}.get(how, "click"), name)


# ------------------------------------------------------------- reading the screen ---

class _Reader:
    """Keeps screen_reader.ps1 open and asks it things."""

    def __init__(self):
        self.process, self.answers = None, None
        self.lock = threading.Lock()
        self.failures = 0
        self.trouble = False  # the last question got no proper answer

    def _open(self):
        shell = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        self.process = subprocess.Popen(
            [str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(READER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.answers = queue.Queue()

        def read(lines, answers):
            for line in lines:
                answers.put(line)
            answers.put(None)

        threading.Thread(target=read, args=(self.process.stdout, self.answers), daemon=True).start()
        self._next(30)  # {"ready": true}

    def _next(self, seconds):
        line = self.answers.get(timeout=seconds)
        if line is None:
            raise RuntimeError("the screen reader closed")
        return json.loads(line)

    def ask(self, seconds=6, **question):
        """The items found, or [] if that didn't work."""
        self.trouble = True
        if os.name != "nt" or self.failures >= 3:
            return []
        with self.lock:
            try:
                if self.process is None or self.process.poll() is not None:
                    self._open()
                if question:
                    self.process.stdin.write(json.dumps(question) + "\n")
                    self.process.stdin.flush()
                    answer = self._next(seconds)
                    if answer.get("error"):
                        print(f"  [click] {question['op']}: {str(answer['error'])[:150]}")
                    self.failures, self.trouble = 0, bool(answer.get("error"))
                    return answer.get("items") or []
            except Exception as e:
                self.failures += 1
                print(f"  [click] The screen reader didn't answer ({type(e).__name__}: {e}).")
                if self.process:
                    self.process.kill()  # a late answer mustn't be taken for the next one
                self.process = None
            return []


_reader = _Reader()


def start():
    """Open the reader in the background, so the first click is quick too."""
    if os.name == "nt":
        threading.Thread(target=_reader.ask, daemon=True).start()


def _windows():
    """(the window in front that isn't Steward's, the places of the terminal he runs in, if any).
    The app's own window isn't in the second list: it stays out of pictures and steps aside by itself."""
    import ctypes
    from ctypes import wintypes

    import screen
    user32, own = screen._own_windows()
    dwmapi = ctypes.WinDLL("dwmapi")

    def place(handle):
        r = wintypes.RECT()
        user32.GetWindowRect(wintypes.HWND(handle), ctypes.byref(r))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    front = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def check(handle, _):
        window = wintypes.HWND(handle)
        kind, title = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(window, kind, 64)
        user32.GetWindowTextW(window, title, 256)
        if kind.value == "TkTopLevel" and "steward" in title.value.lower():
            return True
        if handle in own or not user32.IsWindowVisible(window) or user32.IsIconic(window) \
                or not user32.GetWindowTextLengthW(window):
            return True
        hidden = wintypes.DWORD()
        dwmapi.DwmGetWindowAttribute(window, 14, ctypes.byref(hidden), 4)
        _, _, w, h = place(handle)
        if hidden.value or w < 100 or h < 60:
            return True
        front.append(handle)
        return False

    user32.EnumWindows(check, 0)
    return (front[0] if front else None), [place(w) for w in own]


def _inside(x, y, places):
    return any(px <= x < px + w and py <= y < py + h for px, py, w, h in places)


def _names(window):
    """[(text, (x, y, width, height), kind)] from the window itself."""
    return [(str(i[0]), tuple(i[1:5]), i[5]) for i in _reader.ask(op="names", window=window)] if window else []


def _words(own):
    """[[(word, place), ...] for each line] read from a picture of the screen, without Steward's own window."""
    import screen
    from PIL import ImageDraw
    with screen._out_of_the_picture():
        picture = screen.grab()
    draw = ImageDraw.Draw(picture)
    for x, y, w, h in own:  # or he'd find what you just said to him in the chat
        draw.rectangle((x, y, x + w, y + h), fill="black")
    zoom = min(1.0, 2500 / max(picture.size))  # Windows can't read bigger pictures than about this
    if zoom < 1:
        picture = picture.resize((round(picture.width * zoom), round(picture.height * zoom)))
    handle, path = tempfile.mkstemp(suffix=".bmp")
    os.close(handle)
    try:
        picture.save(path)
        lines = {}
        for text, x, y, w, h, line in _reader.ask(op="read", picture=path):
            lines.setdefault(line, []).append((str(text), tuple(round(v / zoom) for v in (x, y, w, h))))
        return _join_rows(list(lines.values()))
    finally:
        os.unlink(path)


# ----------------------------------------------------------------- finding the name ---

def _letters(text):
    return re.sub(r"[\W_]+", "", text.lower())


def _score(wanted, text):
    """How well a text on the screen fits the name: 1 is the same, 0 is not at all."""
    a, b = _letters(wanted), _letters(text)
    if not a or not b:
        return 0
    if a == b:
        return 1.0
    if len(a) < 4:
        return 0  # "OK" must be exactly "OK"
    if b.startswith(a):
        if len(a) / len(b) > 0.7:
            return 0.95  # "begin descen"
        words = " ".join(re.findall(r"[^\W_]+", text.lower())) + " "
        # "Puffer Party 10,652 playing" is Puffer Party, but "Playlists" isn't Play.
        return 0.85 if len(b) < 60 and words.startswith(" ".join(re.findall(r"[^\W_]+", wanted.lower())) + " ") else 0
    likeness = difflib.SequenceMatcher(None, a, b).ratio()
    if likeness >= 0.86:
        return 0.9 * likeness
    # Misheard: "Descent" for DESCEND.
    return 0.77 if likeness >= 0.8 and len(a) >= 6 and a[:3] == b[:3] else 0


def _union(places):
    x, y = min(p[0] for p in places), min(p[1] for p in places)
    return x, y, max(p[0] + p[2] for p in places) - x, max(p[1] + p[3] for p in places) - y


def _join_rows(lines):
    """Windows takes "BEGIN    DESCENT" with wide spaces for two texts. Put neighbours on the same row back together."""
    rows = []
    for line in sorted(lines, key=lambda l: _union([p for _, p in l])[0]):
        x, y, _, h = _union([p for _, p in line])
        for row in rows:
            rx, ry, rw, rh = _union([p for _, p in row])
            if abs((y + h / 2) - (ry + rh / 2)) < min(h, rh) / 2 and max(h, rh) < 2 * min(h, rh) and x - (rx + rw) < 2 * max(h, rh):
                row.extend(line)
                break
        else:
            rows.append(list(line))
    return rows


def _phrases(lines, longest):
    """Every run of words next to each other, so "BEGIN DESCENT" is found inside a longer line."""
    for line in lines:
        for i in range(len(line)):
            for j in range(i + 1, min(len(line), i + longest) + 1):
                yield " ".join(w for w, _ in line[i:j]), _union([p for _, p in line[i:j]]), "words"


_PRESSABLE = {"Button", "Hyperlink", "TabItem", "MenuItem", "ListItem", "CheckBox", "RadioButton", "SplitButton", "TreeItem", "ComboBox"}


class Several(Exception):
    """The same name is in more than one place: the AI has to choose."""


def best(wanted, found):
    """The one place that fits the name, as (text, place). None if there isn't one."""
    scored = [(_score(wanted, text), text, place, kind) for text, place, kind in found]
    top = max((s for s, *_ in scored), default=0)
    if top < 0.77:
        return None
    good = [s for s in scored if s[0] >= top - 0.001]
    buttons = [s for s in good if s[3] in _PRESSABLE]
    good = sorted(buttons or good, key=lambda s: s[2][2] * s[2][3])  # smallest first
    _, text, place, _ = good[0]
    x, y = place[0] + place[2] / 2, place[1] + place[3] / 2
    if any(not _inside(x, y, [other[2]]) for other in good[1:]):
        raise Several(f"there is more than one {text[:40]!r} on the screen")
    return text, place


# -------------------------------------------------------------------------- the click ---

def click(kind, name):
    """Find the name on the screen and click it. Returns what to say, or None if the AI should do it."""
    if os.name != "nt" or safety.PANIC.is_set():
        return None
    started = time.time()
    window_link.send("working", step=f"Click {name}"[:60])  # his window becomes a small panel that can step aside
    try:
        return _click(kind, name, started)
    except Several as e:
        print(f"  [click] Leaving this to the AI: {e}.")
        return None
    except Exception as e:
        print(f"  [click] {type(e).__name__}: {e}")
        return None
    finally:
        window_link.send("work_over")


def _look(name, window, own):
    found = best(name, _names(window))
    if found:
        x, y = _middle(found[1])
        if _inside(x, y, own) or _shows(window, x, y):
            return found
    return best(name, _phrases(_words(own), max(8, 2 * len(_letters(name)))))


def _middle(place):
    return round(place[0] + place[2] / 2), round(place[1] + place[3] / 2)


def _hit(x, y):
    """(the window you'd hit at x, y, its title)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    user32.GetAncestor.argtypes, user32.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    top = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2)
    title = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(wintypes.HWND(top), title, 256)
    return top, title.value


def _is_app(title):
    """Is this the title of Steward's own window?"""
    return window_link.active and "steward" in title.lower()


def _shows(window, x, y):
    """Is this window what you'd hit at x, y, and not another one lying over it? His own window doesn't
    count: it steps aside."""
    top, title = _hit(x, y)
    return top == window or _is_app(title)


def _click(kind, name, started):
    import screen
    gui = screen._gui()
    window, own = _windows()
    found = _look(name, window, own)
    bring_back = None
    try:
        if own and (found is None or _inside(*_middle(found[1]), own)):
            bring_back = screen._put_away()  # his own window may be lying over it
            window, own = _windows()
            found = _look(name, window, own)
        if found is None:
            print(f"  [click] Couldn't find one clear \"{name}\" ({time.time() - started:.1f}s).")
            return None
        text, place = found
        label = text if len(text) <= 60 else name
        question = screen._needs_yes({"do": kind, "target": label}) or screen._needs_yes({"do": kind, "target": name})
        if question:
            if not safety.confirm(question):
                return "Very good, sir. I've left it alone."
            again = _look(name, *_windows())  # the screen may have changed while you were answering
            if again is None:
                return "It isn't there any more, sir."
            place = again[1]
        x, y = _middle(place)
        width, height = gui.size()
        if safety.PANIC.is_set():
            return "Stopped, sir."
        if not (2 <= x < width - 2 and 2 <= y < height - 2):
            return None
        problem = screen._make_room({"do": kind, "x": x, "y": y}, (width, height), (width, height))
        if problem:
            print(f"  [click] {problem}")
            return None
        for _ in range(10):  # until his window has really moved
            title = _hit(x, y)[1]
            if not _is_app(title):
                break
            time.sleep(0.05)
        else:
            print("  [click] My own window was in the way.")
            return None
        gui.moveTo(x, y, duration=0.1)
        if kind == "right_click":
            gui.click(button="right")
        else:
            gui.click(clicks=2 if kind == "double_click" else 1, interval=0.08)
        print(f"  [click] {label!r} at {x},{y} in {time.time() - started:.1f}s, without the AI.")
        return "Done, sir."
    finally:
        if bring_back:
            bring_back()


def slowly(kind, name):
    """The AI looks at the screen and clicks. Straight away, without first asking another AI what to do.
    Returns what to say, or None if no AI can see the screen."""
    return by_looking(f'{kind.replace("_", " ").capitalize()} "{name}". Only that.')


def by_looking(task):
    """Do this with use_screen. Returns what to say, or None if no AI can see the screen."""
    import screen
    import tools
    if not screen._helpers():
        return None
    result, is_error = tools.run_tool("use_screen", {"task": task})
    if is_error:
        return ("I couldn't get a look at the screen just now, sir. The free AI limit is probably used up, "
                "so please try again in a minute.")
    if result.startswith("The user said no"):
        return "Very good, sir. I've left it alone."
    if result.startswith("Stopped, because"):
        return "You took the mouse, sir, so I stopped."
    if result.startswith("Stopped"):
        return "Stopped, sir."
    result = re.sub(r"\s*(?:Tell the user .*|Don't start again .*)$", "", result)
    return re.sub(r"^(?:Done|Not finished)[.:]\s*", "", result) or "Done, sir."


# ------------------------------------------------------- the screen as text, for the AI ---

def as_text(most=90):
    """What's on the screen as lines like "Button 'Play' 512,430" (places from 0 to 1000), or "" if unknown.
    An AI reads this far quicker than a picture."""
    import screen
    if os.name != "nt":
        return ""
    width, height = screen._gui().size()
    window, own = _windows()
    found = [i for i in _names(window) if i[2] in _PRESSABLE or i[2] in ("Edit", "Text", "Document", "Slider")]
    for line in _words(own):
        found.append((" ".join(w for w, _ in line), _union([p for _, p in line]), "words"))
    lines, seen = [], []
    for text, place, kind in found:
        x, y = _middle(place)
        text = re.sub(r"\s+", " ", text).strip()[:70]
        if kind == "Edit" and not text:
            text = "(box without a name)"
        if not _letters(text) or not (0 <= x < width and 0 <= y < height) or _inside(x, y, own):
            continue
        if any(_letters(text) == t and _inside(x, y, [p]) for t, p in seen):
            continue  # the same thing, seen both ways
        seen.append((_letters(text), place))
        lines.append((y, f"{kind} {text!r} {round(x / width * 1000)},{round(y / height * 1000)}"))
    # Things you can press matter most when there's too much.
    lines.sort(key=lambda l: l[1].startswith(("words", "Text")))
    return "\n".join(l for _, l in sorted(lines[:most], key=lambda l: l[0]))
