"""
Draws the time left on Steward's timers in the black window: in its title bar (so it shows in the
taskbar too) and, on Windows in voice mode, on a line that ticks down while he's listening.

This file only draws. The timers themselves are in timers.py: anything else that wants to show
them, such as a proper window, can call timers.snapshot() once a second instead.
"""
import platform
import shutil
import sys
import threading

import timers

WINDOWS = platform.system() == "Windows"
TITLE = "Steward"

_lock = threading.Lock()
_line = ""  # the countdown line that's on the screen right now
_title = ""


def clock(seconds) -> str:
    """605 -> "10:05", 3725 -> "1:02:05"."""
    s = max(0, int(-(-seconds // 1)))  # round up, so it reaches 0:00 exactly when time's up
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def text() -> str:
    """e.g. "9:41 left (pasta), 24:10 left". Empty when no timer is running."""
    return ", ".join(f"{clock(t['left'])} left" + (f" ({t['label']})" if t["label"] else "")
                     for t in timers.snapshot())


def show_title():
    """Put the time left in the window's title bar. timers.py calls this while timers run."""
    global _title
    left = text()
    title = f"{left} - {TITLE}" if left else TITLE
    if title == _title:
        return
    _title = title
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(title)
    elif sys.stdout.isatty():
        with _lock:
            print(f"\033]0;{title}\a", end="", flush=True)


def show_line():
    """Draw or refresh the countdown line. Only on Windows: elsewhere it would cover what you're typing."""
    global _line
    if not WINDOWS or not sys.stdout.isatty():
        return
    left = text()
    new = f"[timer] {left}"[:shutil.get_terminal_size().columns - 1] if left else ""
    with _lock:
        if new != _line:
            print("\r" + new.ljust(len(_line)) + ("" if new else "\r"), end="", flush=True)
            _line = new


def hide_line():
    """Wipe the countdown line, so the next message starts on a clean line."""
    global _line
    with _lock:
        if _line:
            print("\r" + " " * len(_line) + "\r", end="", flush=True)
            _line = ""
