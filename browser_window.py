"""
Finds the browser window you're using, so pages open there (as a new tab) and not in another browser.

Only for Windows. It asks Windows for the open windows from front to back, and takes the first
browser: usually the one right behind Steward's own window.
"""
import os
from pathlib import Path


def find(programs):
    """The front-most window that belongs to one of these programs, e.g. {"chrome.exe", "msedge.exe"}.
    Returns (window, full path of the program), or None."""
    if os.name != "nt":
        return None
    try:
        return _find({p.lower() for p in programs})
    except Exception as e:  # never let this stop a page from opening
        print(f"  [browser] Couldn't look at the open windows ({type(e).__name__}: {e}).")
        return None


def _find(programs):
    import ctypes
    from ctypes import wintypes
    user32, kernel32, dwmapi = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("dwmapi")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    open_ones, minimized = [], []

    def program_of(window):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
        process = kernel32.OpenProcess(0x1000, False, pid.value)  # only allowed to ask its name
        if not process:
            return ""
        try:
            path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            return path.value if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)) else ""
        finally:
            kernel32.CloseHandle(process)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def check(handle, _):
        window = wintypes.HWND(handle)
        if not user32.IsWindowVisible(window) or not user32.GetWindowTextLengthW(window):
            return True
        kind = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(window, kind, 64)
        if kind.value not in ("Chrome_WidgetWin_1", "MozillaWindowClass"):
            return True
        hidden = wintypes.DWORD()  # on another virtual desktop, or not really shown
        dwmapi.DwmGetWindowAttribute(window, 14, ctypes.byref(hidden), 4)
        if hidden.value:
            return True
        path = program_of(window)
        if Path(path).name.lower() in programs:
            (minimized if user32.IsIconic(window) else open_ones).append((handle, path))
            return not open_ones  # the first one that's open is the front one: stop looking
        return True

    user32.EnumWindows(check, 0)
    return (open_ones or minimized or [None])[0]


def bring_to_front(window):
    """Make this the active window, so the browser opens the page in it and not in another of its windows."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    if user32.IsIconic(wintypes.HWND(window)):
        user32.ShowWindow(wintypes.HWND(window), 9)  # un-minimize
    user32.SetForegroundWindow(wintypes.HWND(window))
