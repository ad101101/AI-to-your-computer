"""
Connects your Google Calendar for you: "connect my Google Calendar", or say yes when he offers.

Steward opens Google Calendar's settings in your browser, clicks through to the calendar's private link and presses its
copy button. The clicking works like any other job on the screen (screen.py), so an AI sees pictures of that page. Google shows
the link itself as dots, and he never uncovers it. This file picks the copied link up from the clipboard on your own computer,
gives it to my_calendar.py and empties the clipboard. The AI never gets the link.

If he can't finish, the steps are in his window. Press the copy button yourself, and he does the rest: for ten minutes he
keeps an eye on the clipboard, and only for a private calendar link.
"""
import os
import platform
import re
import shutil
import subprocess
import threading
import time

import my_calendar
import safety

SETTINGS = "https://calendar.google.com/calendar/r/settings"
WATCH_SECONDS = 10 * 60
JOB = ("Google Calendar's settings are open in the browser. Copy the calendar's private link to the clipboard: "
       "1. In the list on the left, under 'Settings for my calendars', click the first calendar, which is the owner's own. "
       "2. Click 'Integrate calendar' in the list under it. "
       "3. Find 'Secret address in iCal format' (not 'Public address in iCal format') and click the copy button at the right end of its box. "
       "If Google shows a security warning about it, click OK. "
       "You're done as soon as it's copied. Never click the eye button that shows the address, never click Reset, and change no setting. "
       "If Google asks to sign in, or there is no secret address, stop and say so.")

# The private link only. The public one next to it doesn't work for most calendars.
_SECRET = re.compile(r"https://calendar\.google\.com/calendar/ical/[^\s/]+/private-[^\s/]+/[\w-]+\.ics")

announce = print   # steward.py sets this: says something nobody asked for just now
_watch = None      # the _Watch that's running


# ------------------------------------------------------------ the clipboard ---

def _windows_clipboard(clear=False):
    """The copied text on Windows, or "". clear: empty the clipboard instead."""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wintypes.UINT], wintypes.HANDLE
    kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [wintypes.HANDLE], ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
    for _ in range(10):  # another program may be using it for a moment
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return ""
    try:
        if clear:
            user32.EmptyClipboard()
            return ""
        data = user32.GetClipboardData(13)  # 13 = text
        place = kernel32.GlobalLock(data) if data else None
        if not place:
            return ""
        try:
            return ctypes.wstring_at(place)
        finally:
            kernel32.GlobalUnlock(data)
    finally:
        user32.CloseClipboard()


def _clipboard() -> str:
    try:
        if os.name == "nt":
            return _windows_clipboard()
        command = (["pbpaste"] if platform.system() == "Darwin" else
                   ["wl-paste", "-n"] if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-paste") else
                   ["xclip", "-selection", "clipboard", "-o"])
        return subprocess.run(command, capture_output=True, text=True, timeout=3).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def _empty_clipboard():
    """So the link can't be pasted somewhere by accident."""
    try:
        if os.name == "nt":
            _windows_clipboard(clear=True)
        elif platform.system() == "Darwin":
            subprocess.run(["pbcopy"], input="", text=True, timeout=3)
        elif os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
            subprocess.run(["wl-copy", "--clear"], timeout=3)
        else:
            subprocess.run(["xclip", "-selection", "clipboard"], input="", text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass


# ------------------------------------------------------------- the waiting ---

class _Watch:
    """Waits in the background until the private link is copied, then connects the calendar."""

    def __init__(self):
        self.lock = threading.Lock()
        self.found = threading.Event()    # the link was copied
        self.done = threading.Event()     # and tried: self.reply says how it went
        self.stopped = threading.Event()
        self.reply = ""
        self.speak_up = False             # say the reply by himself: nobody is waiting for it any more
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        end = time.time() + WATCH_SECONDS
        while time.time() < end and not self.stopped.is_set():
            link = _SECRET.search(_clipboard())
            if link:
                self.found.set()
                _empty_clipboard()
                reply = my_calendar.connect(link[0])
                with self.lock:
                    self.reply = reply
                    self.done.set()
                    speak_up = self.speak_up
                if speak_up:
                    announce(reply)
                return
            self.stopped.wait(0.5)

    def answer(self, seconds):
        """How it went, or "" if the link isn't there after so many seconds. Then he speaks up by himself later."""
        if self.found.wait(seconds):
            self.done.wait(30)
        with self.lock:
            self.speak_up = not self.done.is_set()
            return self.reply


def stop():
    """Stop looking at the clipboard."""
    global _watch
    if _watch:
        _watch.stopped.set()
    _watch = None


def set_up() -> str:
    """Connect Google Calendar on the screen. Returns what to say."""
    global _watch
    import quick_click
    import tools
    stop()
    _, is_error = opened = tools.run_tool("open_website", {"url": SETTINGS})
    if is_error or not opened[0].startswith("Opened"):
        my_calendar.show_setup()
        return "I couldn't open Google Calendar, sir. The steps are in my window."
    _watch = watch = _Watch()
    time.sleep(4)  # the page needs a moment
    said = None if safety.PANIC.is_set() else quick_click.by_looking(JOB)
    if safety.PANIC.is_set():
        stop()
        return "Stopped, sir."
    reply = watch.answer(3)
    if reply:
        return reply
    my_calendar.show_setup()
    help_me = ("Google Calendar's settings are open, and the steps are in my window. Once you press the copy button next to the secret "
               "address, I'll do the rest.")
    if said is None:  # no AI that can see the screen
        return help_me
    print(f"[calendar] The screen job ended with: {my_calendar.hide_links(said)}")
    if re.search(r"\b(?:sign(?:ed|ing)? ?-?in|log(?:ged|ging)? ?-?in|password)\b", said, re.I):
        return "Google wants you to sign in first, sir. Once you have, say: connect my Google Calendar."
    return f"I couldn't finish it by myself, sir. {help_me}"
