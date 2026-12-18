"""Keep Steward up to date. The start files run this before Steward starts.

It asks the website which version is newest. If yours is older, it downloads the
new Steward.zip, checks it isn't damaged, and copies the new files over the old
ones. Your keys (gemini_key.txt, api_key.txt) and the .venv folder are never
touched. If you changed config.py, your copy is kept as config-before-update.py.

Exit codes: 0 = carry on, 3 = the start file itself changed, so start again.
Any problem (offline, website down) just means "carry on with what you have".
"""
import hashlib
import io
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = HERE.parent if HERE.name == "app" else HERE  # folder with the start files
START_FILES = {"Start Steward (Windows).bat", "Start Steward (Mac).command", "start-steward.sh"}
NEVER_TOUCH = {"gemini_key.txt", "api_key.txt"}


def fetch(url, timeout):
    req = urllib.request.Request(f"{url}?t={int(time.time())}", headers={"User-Agent": "Steward-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def main():
    try:
        import config
        if not getattr(config, "AUTO_UPDATE", True):
            return 0
        base = getattr(config, "UPDATE_URL", "https://steward-ai.codeswap.workers.dev/download/")
    except Exception:
        base = "https://steward-ai.codeswap.workers.dev/download/"

    mine = (HERE / "VERSION").read_text().strip() if (HERE / "VERSION").exists() else ""
    try:
        latest, zip_hash = fetch(base + "version.txt", 5).decode().split()[:2]
    except Exception:
        return 0  # offline or website busy: just start the version you have
    if latest == mine:
        return 0

    print("[update] A newer Steward is out. Updating (your keys and settings stay)...")
    try:
        data = fetch(base + "Steward.zip", 60)
        if hashlib.sha256(data).hexdigest() != zip_hash:
            print("[update] The download looked damaged, so I skipped it. Starting the version you have.")
            return 0
        zf = zipfile.ZipFile(io.BytesIO(data))
    except Exception as e:
        print(f"[update] Couldn't download the update ({type(e).__name__}). Starting the version you have.")
        return 0

    changed = set()
    for info in zf.infolist():
        name = info.filename
        if info.is_dir() or not name.startswith("Steward/"):
            continue
        rel = Path(name[len("Steward/"):])
        if ".." in rel.parts or rel.is_absolute() or rel.name in NEVER_TOUCH:
            continue
        if rel.parts[0] == "app":
            target = HERE.joinpath(*rel.parts[1:])
        else:
            target = TOP / rel
        new = zf.read(info)
        old = target.read_bytes() if target.exists() else None
        if old == new:
            continue
        if rel.name == "config.py" and old is not None:
            (HERE / "config-before-update.py").write_bytes(old)  # keep their settings
            print("[update] Settings file updated. Your old one is saved as config-before-update.py.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(new)
        if info.external_attr >> 16 & 0o111:
            target.chmod(0o755)
        changed.add(rel.name)

    if changed & {"requirements.txt", "install_deps.py"}:
        marker = HERE / ".venv" / "steward-installed.txt"
        if marker.exists():
            marker.unlink()  # new parts to install: the start file will do it
    print(f"[update] Done: {len(changed)} file(s) updated.")
    return 3 if changed & START_FILES else 0


if __name__ == "__main__":
    sys.exit(main())
