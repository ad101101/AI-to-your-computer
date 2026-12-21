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

HERE = Path(__file__).resolve().parent
TOP = HERE.parent if HERE.name == "app" else HERE  # folder with the start files
ICON = HERE / "steward.ico"
DONE = HERE / "shortcut_made.txt"  # so we only make it once, and don't bring back one you deleted
# Bump this when the shortcut itself changes, so everyone's shortcut gets remade once.
SHORTCUT_VERSION = "v2"  # v2: Windows shortcut runs cmd.exe, so it always opens the black window

# PowerShell reads the paths from environment variables, so spaces and quotes in them are safe.
WINDOWS_SCRIPT = r"""
$shell = New-Object -ComObject WScript.Shell
$made = @()
foreach ($folder in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
  if (-not $folder) { continue }
  $link = $shell.CreateShortcut((Join-Path $folder 'Steward.lnk'))
  # Run the start file through cmd.exe, so the shortcut always opens the black window,
  # even if .bat files were set to open in Notepad or another app.
  $link.TargetPath = $env:STEWARD_CMD
  $link.Arguments = '/c ""' + $env:STEWARD_TARGET + '""'
  $link.WorkingDirectory = $env:STEWARD_DIR
  if (Test-Path $env:STEWARD_ICON) { $link.IconLocation = $env:STEWARD_ICON + ',0' }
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


def windows():
    target = TOP / "Start Steward (Windows).bat"
    if not target.exists():
        raise RuntimeError(f"couldn't find {target.name}")
    cmd = os.environ.get("ComSpec") or r"C:\Windows\System32\cmd.exe"
    env = dict(os.environ, STEWARD_TARGET=str(target), STEWARD_DIR=str(TOP), STEWARD_ICON=str(ICON),
               STEWARD_CMD=cmd)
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
    start = TOP / "Start Steward (Mac).command"
    link.write_text(f"#!/bin/bash\n# Shortcut made by Steward. Double-click to start him.\n"
                    f"exec {shlex.quote(str(start))}\n")
    link.chmod(0o755)
    return "your Desktop (Steward.command)"


def linux():
    start = TOP / "start-steward.sh"
    entry = ("[Desktop Entry]\nType=Application\nName=Steward\nComment=Start Steward, your voice assistant\n"
             f"Exec=bash {shlex.quote(str(start))}\nPath={TOP}\nIcon={ICON}\nTerminal=true\n")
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
    if first_run and DONE.exists() and SHORTCUT_VERSION in DONE.read_text():
        return 0
    system = platform.system()
    try:
        where = windows() if system == "Windows" else mac() if system == "Darwin" else linux()
    except Exception as e:
        print(f"[shortcut] Couldn't make a desktop shortcut ({e}). You can still start Steward from this folder.")
        if first_run:
            DONE.write_text(f"failed {SHORTCUT_VERSION}\n")  # don't try again on every start
        return 0
    DONE.write_text(f"made {SHORTCUT_VERSION}\n")
    print(f"[shortcut] Made a Steward shortcut on {where}. Next time, just double-click it.")
    if system == "Linux":
        print("[shortcut] If your Desktop shows it as untrusted, right-click it and choose 'Allow Launching'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
