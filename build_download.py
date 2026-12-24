"""Rebuild the website's downloads (docs/download/Steward-Windows.zip and friends) from the app files.
Run after changing the app:  python build_download.py

Inside each zip, the start file and READ ME sit at the top so people see them right away,
and the app itself is tucked into an "app" folder.
"""
import hashlib
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
TOP = ["Start Steward (Windows).bat", "Start Steward (Mac).command", "start-steward.sh"]
<<<<<<< HEAD
APP = ["app.py", "window_link.py", "steward.py", "brain.py", "config.py", "safety.py", "tools.py", "virus_check.py", "cputemp.py", "cpu_setup.ps1", "screen.py", "word_app.py", "word_edit.ps1", "sites.py", "browser_window.py", "quick_click.py", "quick_answer.py", "screen_reader.ps1", "voice.py", "vision.py", "pasted.py", "reader.py", "timers.py", "suggestions.py", "at_computer.py", "gputemp.py", "countdown.py", "my_name.py", "his_name.py",
=======
APP = ["app.py", "window_link.py", "steward.py", "brain.py", "config.py", "safety.py", "tools.py", "virus_check.py", "cputemp.py", "cpu_setup.ps1", "screen.py", "word_app.py", "word_edit.ps1", "sites.py", "browser_window.py", "quick_click.py", "screen_reader.ps1", "voice.py", "vision.py", "pasted.py", "reader.py", "timers.py", "suggestions.py", "turn_sound.py", "at_computer.py", "gputemp.py", "countdown.py", "my_name.py", "his_name.py",
>>>>>>> origin/main
       "requirements.txt", "install_deps.py", "update.py", "make_shortcut.py", "steward.ico", "README.md", "webpages.py",
       "chrome-helper/manifest.json", "chrome-helper/background.js", "chrome-helper/page.js"]
EXECUTABLE = {"Start Steward (Mac).command", "start-steward.sh"}

# One download per kind of computer, so people only see the start file they need.
# On a Mac, start-steward.sh does the real work, so it sits in the app folder.
SYSTEMS = {
    "Windows": ["Start Steward (Windows).bat"],
    "Mac": ["Start Steward (Mac).command"],
    "Linux": ["start-steward.sh"],
}

HOW_TO_START = {
    "Windows": 'Double-click "Start Steward (Windows).bat"',
    "Mac": 'Double-click "Start Steward (Mac).command"\n'
           '(first time only: right-click it, choose Open, then Open again)',
    "Linux": "Run ./start-steward.sh in a terminal",
}

READ_ME = """HOW TO START STEWARD
====================

{start}

You need Python 3.10 or newer from https://www.python.org/downloads/{python_tip}

Steward's window opens. The first start takes a minute or two while everything
installs, then asks you to pick a brain, once: Groq (FREE with a free account
at https://console.groq.com/keys, the fastest), Google Gemini (FREE key from
https://aistudio.google.com/apikey) or Claude (paid, from
https://console.anthropic.com).
After that it starts in seconds. The first start also puts a "Steward"
shortcut on your Desktop, so next time just double-click that.
The first time, he asks what you'd like to call him (Steward, or any name
you like) and what he should call you.
Just ask him a question out loud, no need to say his name.
You can also type, or paste text and pictures with Ctrl+V.
Press Ctrl+Shift+G in any program to bring up his window.
Press Stop in his window, or Ctrl+Shift+X at any time, to stop him.
Close the window to switch him off.

The "app" folder holds the program itself. You don't need to open it.
"""
PYTHON_TIP = '\n(tick "Add Python to PATH" when installing).'


def read_me(system=None):
    """The READ ME for one system, or for all of them when system is None."""
    if system:
        start, tip = HOW_TO_START[system], PYTHON_TIP if system == "Windows" else ""
    else:
        start = "\n\n".join(f"{name}:\n{how}" for name, how in HOW_TO_START.items())
        tip = PYTHON_TIP.replace("(tick", "(Windows: tick")
    return READ_ME.format(start=start, python_tip=tip).replace("\n", "\r\n").encode()


def add(z, arcname, data, executable=False):
    info = zipfile.ZipInfo(f"Steward/{arcname}", date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    info.create_system = 3  # unix, so a Mac keeps the double-click permission
    z.writestr(info, data)


# The version is a fingerprint of every file, so any change makes a new version.
files = [(n, (ROOT / n).read_bytes()) for n in TOP + APP]
version = hashlib.sha256(b"".join(n.encode() + b"\0" + d for n, d in files)).hexdigest()[:12]

DOWNLOADS = ROOT / "docs" / "download"
DOWNLOADS.mkdir(parents=True, exist_ok=True)


def build(filename, top, readme, app):
    """Write one zip and return its fingerprint."""
    out = DOWNLOADS / filename
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in top:
            add(z, name, (ROOT / name).read_bytes(), name in EXECUTABLE)
        add(z, "READ ME.txt", readme)
        for name in app:
            add(z, f"app/{name}", (ROOT / name).read_bytes(), name in EXECUTABLE)
        add(z, "app/VERSION", version.encode())
    print(f"Wrote {out} ({os.path.getsize(out) // 1024} KB), version {version}")
    return hashlib.sha256(out.read_bytes()).hexdigest()


# Steward.zip has the start files for every system. The website no longer links to it,
# but copies of Steward from before the separate downloads still update from it.
everything = build("Steward.zip", TOP, read_me(), APP + ["start-steward.sh"])
hashes = [f"{system}={build(f'Steward-{system}.zip', top, read_me(system), APP + (['start-steward.sh'] if system == 'Mac' else []))}"
          for system, top in SYSTEMS.items()]

# update.py reads this to see if there's something newer, and checks the zip's fingerprint.
# The version and Steward.zip's fingerprint must stay first: older copies read only those two.
(DOWNLOADS / "version.txt").write_text(" ".join([version, everything, *hashes]) + "\n")
