"""Put a "Steward" shortcut on your Desktop, so you can start him with one double-click.

The start files run this once, on their own. To make the shortcut again later
(for example after deleting it), run:  python make_shortcut.py
Windows also gets a Start menu entry, so you can type "Steward" in Start to find him.
"""
import os
import platform
import shlex
import subprocess
import sys
from pathlib import Path

import config

HERE = Path(__file__).resolve().parent
TOP = HERE.parent if HERE.name == "app" else HERE  # folder with the start files
ICON = HERE / "steward.ico"
DONE = HERE / "shortcut_made.txt"  # so we only make it once, and don't bring back one you deleted
# Bump this when the shortcut itself changes, so everyone's shortcut gets remade once.
SHORTCUT_VERSION = "v5"  # v5: on Windows, Ctrl+Shift+G also closes his window
# The key combo as Windows writes it: "Ctrl+Shift+G". It only goes on the Start menu's shortcut,
# because two shortcuts can't share one.
HOTKEY = config.OPEN_HOTKEY.replace("<", "").replace(">", "").title()
MADE = f"{SHORTCUT_VERSION} {HOTKEY}".strip()  # changing the key combo remakes the shortcut too

VENV = HERE / ".venv"

# PowerShell reads the paths from environment variables, so spaces and quotes in them are safe.
WINDOWS_SCRIPT = r"""
$shell = New-Object -ComObject WScript.Shell
$made = @()
foreach ($folder in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
  if (-not $folder) { continue }
  $link = $shell.CreateShortcut((Join-Path $folder 'Steward.lnk'))
  $link.TargetPath = $env:STEWARD_PROGRAM
  $keys = $folder -eq [Environment]::GetFolderPath('Programs')
  $link.Arguments = if ($keys) { $env:STEWARD_KEY_ARGUMENTS } else { $env:STEWARD_ARGUMENTS }
  $link.WorkingDirectory = $env:STEWARD_DIR
  if (Test-Path $env:STEWARD_ICON) { $link.IconLocation = $env:STEWARD_ICON + ',0' }
  $link.Hotkey = if ($keys) { $env:STEWARD_HOTKEY } else { '' }
  $link.Description = 'Start Steward, your voice assistant'
  $link.Save()
  $made += $folder
}
$made -join "`n"
"""


def desktop_folder():
    home = Path.home()
    for d in (home / "Desktop", home / "OneDrive" / "Desktop"):
        if d.is_dir():
            return d
    return None


def has_window():
    """Can this Python show Steward's own window? If not, the shortcut opens the terminal."""
    try:
        import tkinter  # noqa: F401
        return True
    except ImportError:
        return False


def windows():
    program = VENV / "Scripts" / "pythonw.exe"  # the Python without a black window
    arguments = f'"{HERE / "app.py"}"'
    key_arguments = arguments + " --key"  # see app.py
    if not program.exists() or not has_window():
        # Run the start file through cmd.exe, so it works even if .bat files were set to open in Notepad.
        target = TOP / "Start Steward (Windows).bat"
        if not target.exists():
            raise RuntimeError(f"couldn't find {target.name}")
        program = os.environ.get("ComSpec") or r"C:\Windows\System32\cmd.exe"
        arguments = key_arguments = f'/c ""{target}""'
    env = dict(os.environ, STEWARD_PROGRAM=str(program), STEWARD_ARGUMENTS=arguments, STEWARD_KEY_ARGUMENTS=key_arguments,
               STEWARD_DIR=str(TOP),
               STEWARD_ICON=str(ICON), STEWARD_HOTKEY=HOTKEY)
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", WINDOWS_SCRIPT],
                         env=env, capture_output=True, text=True, timeout=60)
    if out.returncode != 0 or not out.stdout.strip():
        raise RuntimeError(out.stderr.strip() or "PowerShell made no shortcut")
    return "your Desktop and the Start menu"


def mac():
    desk = desktop_folder()
    if not desk:
        raise RuntimeError("couldn't find your Desktop folder")
    link = desk / "Steward.command"
    if has_window():
        app = mac_app(desk / "Steward.app")
        if link.exists() and "Shortcut made by Steward" in link.read_text(errors="ignore"):
            link.unlink()  # the old shortcut, which opened the Terminal
        return f"your Desktop ({app.name})"
    start = TOP / "Start Steward (Mac).command"
    link.write_text(f"#!/bin/bash\n# Shortcut made by Steward. Double-click to start him.\n"
                    f"exec {shlex.quote(str(start))}\n")
    link.chmod(0o755)
    return "your Desktop (Steward.command)"


def mac_app(app):
    """A small Mac app that opens Steward's window, without the Terminal."""
    import plistlib
    program = app / "Contents" / "MacOS" / "Steward"
    program.parent.mkdir(parents=True, exist_ok=True)
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": "Steward", "CFBundleDisplayName": "Steward", "CFBundleIdentifier": "app.steward.voice",
        "CFBundleExecutable": "Steward", "CFBundlePackageType": "APPL", "CFBundleVersion": "1",
        "CFBundleShortVersionString": "1.0", "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "Steward listens to what you ask him.",
        "NSAppleEventsUsageDescription": "Steward opens apps and checks what is playing when you ask."}))
    program.write_text(f"#!/bin/bash\ncd {shlex.quote(str(HERE))} || exit 1\n"
                       f"exec {shlex.quote(str(VENV / 'bin' / 'python'))} app.py\n")
    program.chmod(0o755)
    return app


def linux():
    window = has_window()
    command = (f"{shlex.quote(str(VENV / 'bin' / 'python'))} {shlex.quote(str(HERE / 'app.py'))}" if window
               else f"bash {shlex.quote(str(TOP / 'start-steward.sh'))}")
    entry = ("[Desktop Entry]\nType=Application\nName=Steward\nComment=Start Steward, your voice assistant\n"
             f"Exec={command}\nPath={TOP}\nIcon={ICON}\nTerminal={str(not window).lower()}\nStartupWMClass=Steward\n")
    places = []
    apps = Path.home() / ".local" / "share" / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    for folder in (desktop_folder(), apps):
        if folder:
            f = folder / "steward.desktop"
            f.write_text(entry)
            f.chmod(0o755)
            places.append(str(folder))
    return " and ".join(places)


def main():
    first_run = "--first-run" in sys.argv
    if first_run and DONE.exists() and DONE.read_text().strip() in (f"made {MADE}", f"failed {MADE}"):
        return 0
    system = platform.system()
    try:
        where = windows() if system == "Windows" else mac() if system == "Darwin" else linux()
    except Exception as e:
        print(f"[shortcut] Couldn't make a desktop shortcut ({e}). You can still start Steward from this folder.")
        if first_run:
            DONE.write_text(f"failed {MADE}\n")  # don't try again on every start
        return 0
    DONE.write_text(f"made {MADE}\n")
    print(f"[shortcut] Made a Steward shortcut on {where}. Next time, just double-click it.")
    if system == "Linux":
        print("[shortcut] If your Desktop shows it as untrusted, right-click it and choose 'Allow Launching'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
