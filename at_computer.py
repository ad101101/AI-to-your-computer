"""
Is somebody at the computer? Used for the break reminders (see suggestions.py).

It only asks the system how long ago the mouse or keyboard was last touched, never which keys.
"""
import ctypes
import platform
import subprocess

SYSTEM = platform.system()


def idle_seconds() -> float:
    """Seconds since the mouse or keyboard was last used. 0 if this system can't tell (Linux)."""
    try:
        if SYSTEM == "Windows":
            class LastInput(ctypes.Structure):
                _fields_ = [("size", ctypes.c_uint32), ("time", ctypes.c_uint32)]
            last = LastInput(ctypes.sizeof(LastInput), 0)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
                return 0
            # Both clocks start over at 2**32, so keep the difference inside that too.
            return ((ctypes.windll.kernel32.GetTickCount() - last.time) & 0xFFFFFFFF) / 1000
        if SYSTEM == "Darwin":
            graphics = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
            since = graphics.CGEventSourceSecondsSinceLastEventType
            since.argtypes, since.restype = [ctypes.c_int32, ctypes.c_uint32], ctypes.c_double
            return since(0, 0xFFFFFFFF)  # any kind of input
    except (OSError, AttributeError):
        pass
    return 0


def watching() -> bool:
    """Is a video, a call or a game keeping the screen awake? Then you can be there without touching anything."""
    try:
        if SYSTEM == "Windows":
            state = ctypes.c_uint32()
            asked = ctypes.WinDLL("powrprof").CallNtPowerInformation(16, None, 0, ctypes.byref(state), 4)
            return asked == 0 and bool(state.value & 2)  # ES_DISPLAY_REQUIRED
        if SYSTEM == "Darwin":
            out = subprocess.run(["pmset", "-g", "assertions"], capture_output=True, text=True, timeout=5).stdout
            return any(line.split() == ["PreventUserIdleDisplaySleep", "1"] for line in out.splitlines())
    except (OSError, AttributeError, subprocess.SubprocessError):
        pass
    return False
