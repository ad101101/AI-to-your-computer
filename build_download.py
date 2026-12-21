"""Rebuild docs/download/Steward.zip (the website's Download button) from the app files.
Run after changing the app:  python build_download.py

Inside the zip, the start files sit at the top so people see them right away,
and the app itself is tucked into an "app" folder.
"""
import hashlib
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
TOP = ["Start Steward (Windows).bat", "Start Steward (Mac).command", "start-steward.sh"]
APP = ["steward.py", "brain.py", "config.py", "safety.py", "tools.py", "voice.py", "vision.py", "my_name.py",
       "requirements.txt", "install_deps.py", "update.py", "make_shortcut.py", "steward.ico", "README.md"]
EXECUTABLE = {"Start Steward (Mac).command", "start-steward.sh"}

READ_ME_FIRST = """HOW TO START STEWARD
====================

Windows:  double-click "Start Steward (Windows).bat"
Mac:      double-click "Start Steward (Mac).command"
          (first time only: right-click it, choose Open, then Open again)
Linux:    run ./start-steward.sh in a terminal

You need Python 3.10 or newer from https://www.python.org/downloads/
(Windows: tick "Add Python to PATH" when installing).

The first start takes a few minutes while everything installs, then asks
you to pick a brain, once: press 1 for Groq (FREE with a free account at
https://console.groq.com/keys, the fastest), 2 for Google Gemini (FREE key from
https://aistudio.google.com/apikey) or 3 for Claude (paid, from
https://console.anthropic.com).
After that it starts in seconds. The first start also puts a "Steward"
shortcut on your Desktop, so next time just double-click that.
Say "Steward" to wake him.
Press Ctrl+Shift+X at any time to stop him.

The "app" folder holds the program itself. You don't need to open it.
""".replace("\n", "\r\n")


def add(z, arcname, data, executable=False):
    info = zipfile.ZipInfo(f"Steward/{arcname}", date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    info.create_system = 3  # unix, so a Mac keeps the double-click permission
    z.writestr(info, data)


# The version is a fingerprint of every file, so any change makes a new version.
files = [(n, (ROOT / n).read_bytes()) for n in TOP + APP]
version = hashlib.sha256(b"".join(n.encode() + b"\0" + d for n, d in files)).hexdigest()[:12]

out = ROOT / "docs" / "download" / "Steward.zip"
out.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for name in TOP:
        add(z, name, (ROOT / name).read_bytes(), name in EXECUTABLE)
    add(z, "READ ME FIRST.txt", READ_ME_FIRST.encode())
    for name in APP:
        add(z, f"app/{name}", (ROOT / name).read_bytes())
    add(z, "app/VERSION", version.encode())
# update.py reads this to see if there's something newer, and checks the zip's fingerprint.
zip_hash = hashlib.sha256(out.read_bytes()).hexdigest()
(out.parent / "version.txt").write_text(f"{version} {zip_hash}\n")
print(f"Wrote {out} ({os.path.getsize(out) // 1024} KB), version {version}")
