"""
The ding Steward plays when he has finished talking and it's your turn.

Switch it with the "Ding on" button in his window, or say "turn off the ding" or "turn on the ding".
Your choice is saved in turn_sound.txt and wins over TURN_SOUND in config.py.
The sound itself is made in voice.py (Mouth.ding).
"""
import re
from pathlib import Path

import config
import timers
import window_link

FILE = Path(__file__).resolve().parent / "turn_sound.txt"


def _load() -> bool:
    try:
        saved = FILE.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        saved = ""
    return saved == "on" if saved in ("on", "off") else config.TURN_SOUND


on = _load()


def use(wanted: bool):
    """Switch the ding on or off, and remember it for next time."""
    global on
    on = bool(wanted)
    try:
        FILE.write_text("on\n" if on else "off\n", encoding="utf-8")
    except OSError as e:
        print(f"[ding] Couldn't save that for next time ({e}).")
    tell_window()


def tell_window():
    """So the button in the window shows the right thing."""
    window_link.send("turn_sound", on=on)


def turn_sound(on: bool) -> str:
    """The tool."""
    use(on)
    return "The ding is on: it plays when it's your turn to talk" if on else "The ding is off"


# ------------------------------------------- understanding without the AI ---

# Not "chime": that's what timers play.
_DING = r"(?:the |that |your |this )?(?:(?:ding|beep)(?:ing)?(?: (?:sound|noise)s?)?|(?:my |your )?turn sound)"
_END = r"(?: please| now| again| any ?more)*"
_OFF = re.compile(timers._START + rf"(?:(?:turn|switch) off {_DING}|(?:turn|switch) {_DING} off|"
                  rf"(?:stop|disable|mute|no more) {_DING}|(?:don't|do not) (?:ding|beep)){_END}")
_ON = re.compile(timers._START + rf"(?:(?:turn|switch) (?:back )?on {_DING}|(?:turn|switch) {_DING} (?:back )?on|"
                 rf"(?:enable|unmute) {_DING}){_END}")


def understand(cmd: str):
    """What a simple request about the ding asks for, as (tool, inputs). None if it isn't one."""
    text = timers._plain(cmd)
    if _OFF.fullmatch(text):
        return "turn_sound", {"on": False}
    if _ON.fullmatch(text):
        return "turn_sound", {"on": True}
    return None
