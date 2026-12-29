"""
What Steward says when you come back: "Welcome back, sir."

He greets you when he starts, and when you open his window again after closing it (Ctrl+Shift+G or the icon).
The phrases are mixed, so it isn't the same one every time. Add your own to the lists below: write ", sir"
where he should call you something, and he says your name, sir or ma'am there (see my_name.py).
Don't want it when you open his window? Set WELCOME_BACK = False in config.py.
"""
import random
import threading
import time

import config
import my_name
import window_link

# Short, because you may be about to ask him something.
PHRASES = [
    "Welcome back, sir.",
    "Good to see you again, sir.",
    "Ah, there you are, sir.",
    "At your service, sir.",
    "Always good to have you back, sir.",
    "A pleasure as always, sir.",
    "You were missed, sir.",
    "How may I help, sir?",
]
# Only when he starts.
START_PHRASES = [
    "Welcome back, sir.",
    "Welcome back, sir. I kept everything in order.",
    "Good to see you again, sir.",
    "Ah, there you are, sir. Welcome back.",
    "Welcome home, sir.",
    "You were missed, sir. Welcome back.",
    "A pleasure to have you back, sir.",
]
TOO_LATE = 3  # seconds: a greeting that had to wait longer than this isn't said any more

_last = ""


def part_of_day(hour: int) -> str:
    return "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 18 else "evening"


def _pick(phrases: list) -> str:
    """One of these, but not the one he said last."""
    global _last
    _last = random.choice([p for p in phrases if p != _last])
    return _last


def at_start(hour: int = None) -> str:
    """The first thing he says when he starts, to somebody he knows."""
    hello = f"Good {part_of_day(time.localtime().tm_hour if hour is None else hour)}, sir."
    return _pick(START_PHRASES + [hello + " Welcome back.", hello + " Good to see you again."])


class Greeter:
    """Greets you when his window opens again. opened() is called from the line to the window, so it never waits."""

    def __init__(self, mouth, ears):
        self.mouth, self.ears = mouth, ears
        self._get_next()

    def _get_next(self):
        """Choose the next greeting and make its sound already. He can't hear you while he talks, so it has to be quick."""
        self.next = _pick(PHRASES)
        for way in my_name.ways():
            self.mouth.prepare(self.next.replace(", sir", ", " + way))

    def opened(self):
        if config.WELCOME_BACK:
            threading.Thread(target=self._greet, args=(time.time(),), daemon=True).start()

    def _greet(self, since: float):
        def wanted():
            """Not when you're already talking or typing, when he's busy, or when you've closed the window again."""
            return (window_link.now == "listening" and not self.ears.hearing and not window_link.asking()
                    and not window_link.typed_waiting() and not window_link.put_away and time.time() - since < TOO_LATE)
        if wanted():
            self.mouth.announce(self.next, self.ears, chime=False, save=False, wanted=wanted)
            self._get_next()
