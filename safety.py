"""
Safety: the panic stop and the "are you sure?" confirmations.

- PANIC is a flag. When it is set, Steward stops talking, stops running tools,
  and drops whatever he was doing.
- You can set it with the hotkey in config.py (Ctrl+Shift+X by default),
  by saying "stop", or by slamming the mouse into a screen corner while
  Steward is moving/typing (that one comes from pyautogui).
"""
import re
import threading

import config

PANIC = threading.Event()
panic_count = 0  # goes up with every panic stop, so background speech notices even a short one

# main.py replaces this with a function that asks you (by voice or keyboard)
# and returns True only if you clearly said yes.
_ask_user = None


def set_confirm_function(fn):
    global _ask_user
    _ask_user = fn


# What the user just asked for, word for word (steward.py fills this in).
current_command = ""


def user_said_enter() -> bool:
    """Did the user's own command tell Steward to press Enter? Then asking again is pointless."""
    c = current_command.lower()
    return bool(re.search(r"\b(?:press|hit|push|tap|click)(?: the| on)? (?:enter|return)\b", c)) \
        and not re.search(r"\b(?:don't|dont|don\u2019t|do not|never|without|not)\b", c)


# ---- One yes is enough ----
# Questions the user has said yes to during the current command, as (question, what kind).
# They are forgotten when the next command starts.
_approved = []

RISKY = {
    "delete": r"delet\w*|remov\w*|eras\w*|trash\w*|recycl\w*|wip\w*|uninstall\w*|format\w*",
    "overwrite": r"overwrit\w*|replac\w*",
    "send": r"send\w*|sent|post\w*|submit\w*|repl(?:y|ies|ying)|messag\w*|e-?mail\w*|publish\w*|shar(?:e|es|ing)|tweet\w*",
    "buy": r"buy\w*|pay\w*|purchas\w*|order\w*|checkout|check out|subscrib\w*|book\w*|donat\w*|transfer\w*",
}


def risks(text: str) -> set:
    """Which risky things does this text mention? e.g. {"delete"}"""
    return {kind for kind, words in RISKY.items() if re.search(rf"\b(?:{words})\b", text.lower())}


def start_command(cmd: str, last_question: str = ""):
    """A new command from the user. If it's a yes to what Steward just asked, remember that,
    so the same question isn't asked again."""
    global current_command
    current_command = cmd
    _approved.clear()
    if last_question and len(cmd.split()) <= 8 and is_yes(cmd):
        _approved.append((last_question, "asked"))


def _details(text: str) -> set:
    """Names and numbers in a question: a yes for Bob isn't a yes for Alice."""
    words = re.findall(r"[^\W_][\w'.@-]*", text)
    skip = {"I", "Enter", "Sir", "Master", "Wayne", "Bruce", "Shall", "May", "Should", "Would", "Do", "Can", "Are"}
    return {w.strip(".'").lower() for i, w in enumerate(words)
            if (any(c.isdigit() for c in w) or "@" in w or (i and w[0].isupper())) and w not in skip}


def _already_approved(question: str, kind: str, name: str) -> bool:
    for old, old_kind in _approved:
        if kind == "enter":
            # A yes to opening, typing or sending covers the Enter key it takes. A yes to deleting doesn't.
            if old_kind == "enter" or (not risks(old) & {"delete", "overwrite"} and re.search(
                    r"\b(?:press|enter|keys?|open|type|search|send|submit|post|reply|buy|order)\b", old.lower())):
                return True
        elif old_kind == "enter":
            continue  # a yes to pressing Enter is never a yes to anything else
        elif kind in ("delete", "overwrite"):
            stem = name.rsplit(".", 1)[0] or name
            if kind in risks(old) and any(
                    re.search(rf"(?<!\w){re.escape(n.lower())}(?!\w)", old.lower()) for n in (name, stem)):
                return True
        elif kind == "chat":
            # name is "channel, new line, message": a yes to one message is never a yes to another.
            if all(part.lower() in old.lower() for part in name.split("\n")):
                return True
        elif risks(question) and risks(question) <= risks(old) and _details(question) <= _details(old):
            return True
    return False


def confirm(question: str, kind: str = "other", name: str = "") -> bool:
    """Ask the user a yes/no question, unless they already said yes to it during this command.
    Anything other than a clear yes means no."""
    if _ask_user is None or PANIC.is_set():
        return False
    if _already_approved(question, kind, name):
        print("  [confirm] You already said yes to this, so not asking again.")
        return True
    ok = bool(_ask_user(question))
    if ok:
        _approved.append((question, kind))
    return ok


def panic(reason: str = "hotkey"):
    global panic_count
    print(f"\n[PANIC STOP] ({reason}) Steward is stopping everything.")
    panic_count += 1
    PANIC.set()


def start_panic_hotkey(open_window=None):
    """Listen for the panic hotkey in the background. Works even when another window is focused.
    open_window, if given, is called when config.OPEN_HOTKEY is pressed."""
    try:
        from pynput import keyboard
    except Exception as e:  # pynput can fail on some Linux setups (e.g. Wayland)
        print(f"[warning] Panic hotkey not available ({e}). You can still say 'stop' or press Ctrl+C.")
        return None
    keys = {config.PANIC_HOTKEY: lambda: panic("hotkey")}
    if open_window and config.OPEN_HOTKEY and config.OPEN_HOTKEY != config.PANIC_HOTKEY:
        try:
            keyboard.HotKey.parse(config.OPEN_HOTKEY)
            keys[config.OPEN_HOTKEY] = open_window
        except ValueError:  # a typing mistake there mustn't take the panic stop down with it
            print(f"[warning] I don't understand OPEN_HOTKEY in config.py: {config.OPEN_HOTKEY}")
    listener = keyboard.GlobalHotKeys(keys)
    listener.daemon = True
    listener.start()
    print(f"[safety] Panic stop ready: press {config.PANIC_HOTKEY} any time.")
    return listener


YES_WORDS = {"yes", "yeah", "yep", "yup", "sure", "confirm", "confirmed", "do it", "go ahead", "please do", "affirmative", "correct", "proceed"}
NO_WORDS = {"no", "nope", "nah", "not", "don't", "dont", "do not", "cancel", "stop", "wait", "hold on",
            "hang on", "never mind", "negative"}


def _has(phrase: str, text: str) -> bool:
    return re.search(r"\b" + re.escape(phrase) + r"\b", text) is not None


def is_yes(answer: str) -> bool:
    """Strict: a 'no' word anywhere wins, and a yes word must be present."""
    a = (answer or "").lower()
    if not a.strip():
        return False
    if any(_has(w, a) for w in NO_WORDS):
        return False
    return any(_has(w, a) for w in YES_WORDS)
