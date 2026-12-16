"""Rebuild docs/download/Alfred.zip (the website's Download button) from the app files.
Run after changing the app:  python build_download.py
"""
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
FILES = ["alfred.py", "brain.py", "config.py", "safety.py", "tools.py", "voice.py",
         "requirements.txt", "README.md",
         "Start Alfred (Windows).bat", "Start Alfred (Mac).command", "start-alfred.sh"]
EXECUTABLE = {"Start Alfred (Mac).command", "start-alfred.sh"}

out = ROOT / "docs" / "download" / "Alfred.zip"
out.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for name in FILES:
        info = zipfile.ZipInfo(f"Alfred/{name}", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = (0o100755 if name in EXECUTABLE else 0o100644) << 16
        info.create_system = 3  # unix, so Mac keeps the double-click permission
        z.writestr(info, (ROOT / name).read_bytes())
print(f"Wrote {out} ({os.path.getsize(out) // 1024} KB)")
