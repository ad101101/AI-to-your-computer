"""
CPU temperature on Windows.

Windows doesn't share the CPU temperature by itself. When Steward first starts, he sets up a small
reader for his heat warnings (cpu_setup.ps1 does the work). Windows shows its own "allow changes?" box once, and you click Yes.
After that, each check runs the reader for a second or two and nothing stays open in between. Steward checks when
you ask, and every two minutes for his heat warnings (see suggestions.py).
"""
import ctypes
import hashlib
import os
import subprocess
import threading
import time
from pathlib import Path

import safety

SETUP = Path(__file__).resolve().parent / "cpu_setup.ps1"
FOLDER = Path(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or "C:/Program Files") \
    / "Steward CPU Temperature"
READING = FOLDER / "reading.txt"
TASK = "Steward CPU Temperature"
_SYSTEM32 = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32"

# steward.py points this at Steward's voice, so he can explain before the Windows box appears.
say = print


_one_at_a_time = threading.Lock()  # you can ask while a heat check is running
_setting_up = threading.Lock()  # and while he's still setting the reader up


class NotSetUp(Exception):
    pass


class Problem(Exception):
    """Something to tell the user, in plain words."""


class Declined(Problem):
    """The user clicked No on the Windows box."""


class TryLater(Problem):
    """The user said Yes, but the setup didn't work this time (no internet, for example)."""


def _last_reading():
    """(stamp, lines) from the newest complete reading, or (None, [])."""
    try:
        lines = READING.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return None, []
    if len(lines) < 2 or lines[-1] != "end":
        return None, []  # still being written
    return lines[0], lines[1:-1]


def read(seconds=25):
    """Run the reader and return [(sensor name, celsius)]."""
    with _one_at_a_time:
        return _read(seconds)


def _read(seconds):
    if not (FOLDER / "StewardCpuReader.exe").exists():
        raise NotSetUp
    before, _ = _last_reading()
    r = subprocess.run([str(_SYSTEM32 / "schtasks.exe"), "/run", "/tn", TASK], capture_output=True, timeout=15,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise NotSetUp
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if safety.PANIC.is_set():
            raise Problem("Stopped.")
        stamp, lines = _last_reading()
        if stamp and stamp != before:
            temps = []
            for line in lines:
                name, _, value = line.partition("|")
                if name == "error":
                    raise Problem(f"The temperature reader had a problem: {value}")
                try:
                    temps.append((name, float(value)))
                except ValueError:
                    pass
            return temps
        time.sleep(0.2)
    raise Problem("The temperature reader didn't answer. Windows security or an antivirus may be blocking it.")


def _run_as_admin(program, arguments):
    """Start a program as administrator (Windows shows its Yes/No box) and wait. Returns its exit code."""
    from ctypes import wintypes

    class ExecuteInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(ExecuteInfo)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    info = ExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x40 | 0x100  # give us the process to wait for, and don't return early
    info.lpVerb, info.lpFile, info.lpParameters = "runas", str(program), arguments
    info.hwnd = user32.GetForegroundWindow()  # so the Windows box opens in front
    info.nShow = 0  # hidden
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()
        if error == 1223:  # they clicked No
            raise Declined("The user clicked No on the Windows box, so nothing was installed. "
                          "Don't try again unless they ask.")
        raise Problem(f"Windows wouldn't start the setup (error {error}).")
    try:
        end = time.monotonic() + 300
        while kernel32.WaitForSingleObject(info.hProcess, 200) == 0x102:  # still running
            if safety.PANIC.is_set():
                raise Problem("Stopped waiting. The setup may still finish in the background.")
            if time.monotonic() > end:
                raise TryLater("The setup is taking very long. Check the internet connection, then ask again later.")
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return code.value
    finally:
        kernel32.CloseHandle(info.hProcess)


def _setup_arguments():
    """PowerShell arguments that run cpu_setup.ps1, but only if it's still exactly the file we have now.
    (It runs as administrator, so another program mustn't be able to swap it while the box is showing.)"""
    def quoted(text):
        return "'" + str(text).replace("'", "''") + "'"
    fingerprint = hashlib.sha256(SETUP.read_bytes()).hexdigest()
    user = f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}"
    command = (f"$b = [IO.File]::ReadAllBytes({quoted(SETUP)}); "
               "$h = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($b)).Replace('-', ''); "
               f"if ($h -ne '{fingerprint}') {{ exit 6 }}; "
               f"& ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString($b))) -ForUser {quoted(user)}")
    return f'-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "{command}"'


def set_up_for_warnings(explain) -> bool:
    """Install the reader for the heat warnings, unless it's there already. Returns True if it was installed now.
    explain(text) tells the user what's coming before the Windows box appears."""
    with _setting_up:
        try:
            read()
            return False
        except NotSetUp:
            pass
        set_up(explain, "So that I can warn you if your CPU gets too hot, I need to set up a small temperature reader. "
                        "It's free. Windows will ask for permission, just this once: please click Yes, or No if you'd "
                        "rather not. If you don't see it, look for a shield icon on the taskbar.")
        return True


def set_up(explain, why):
    """Install the reader. Raises Problem if it didn't work."""
    explain(why)
    code = _run_as_admin(_SYSTEM32 / "WindowsPowerShell" / "v1.0" / "powershell.exe", _setup_arguments())
    if code == 0:
        return
    if code == 10:
        raise Problem("The reader is installed, but Windows needs a restart before it works. "
                      "Please restart the computer when it suits you.")
    if code == 5:
        raise Problem("This Windows account isn't an administrator, so the temperature can't be read from it. "
                      "It works from an administrator account.")
    try:
        why = (FOLDER / "problem.txt").read_text(encoding="utf-8-sig").strip()
    except OSError:
        why = f"code {code}"
    raise TryLater(f"The temperature reader couldn't be set up: {why} Ask again to retry.")


def temperatures():
    """[(sensor name, celsius)], setting the reader up first if this is the first time."""
    try:
        return read()
    except NotSetUp:
        pass
    with _setting_up:
        try:
            return read()  # it may have been set up while we waited
        except NotSetUp:
            set_up(say, "I need to set up a small temperature reader first, sir. It's free, and only needed once. "
                        "Windows will ask for permission: please click Yes. If you don't see it, look for a shield icon on "
                        "the taskbar. Then give me about a minute.")
    try:
        return read()
    except NotSetUp:
        raise Problem("The temperature reader was installed, but Windows won't start it.") from None
