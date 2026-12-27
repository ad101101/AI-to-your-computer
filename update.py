"""Keep Steward up to date. The start files run this before Steward starts.

It asks the website which version is newest. If yours is older, it downloads the
new download for your kind of computer, checks it isn't damaged, and copies the new files over the old
ones. Your keys (gemini_key.txt, api_key.txt) and the .venv folder are never
touched. If you changed config.py, your copy is kept as config-before-update.py.

Exit codes: 0 = carry on, 3 = the start file or the window (app.py) changed, so start again.
Any problem (offline, website down) just means "carry on with what you have".
"""
import hashlib
import io
import platform
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = HERE.parent if HERE.name == "app" else HERE  # folder with the start files
START_FILES = {"Start Steward (Windows).bat", "Start Steward (Mac).command", "start-steward.sh"}
SYSTEM = {"Windows": "Windows", "Darwin": "Mac"}.get(platform.system(), "Linux")
MY_START_FILE = {"Windows": "Start Steward (Windows).bat", "Mac": "Start Steward (Mac).command",
                 "Linux": "start-steward.sh"}[SYSTEM]
NEVER_TOUCH = {"gemini_key.txt", "api_key.txt", "groq_key.txt", "groq_skip.txt", "my_name.txt", "my_title.txt", "his_name.txt",
               "suggestions.json", "turn_sound.txt", "icon_place.txt", "chat_history.jsonl", "calendar_link.txt", "my_location.txt",
               "about_you.json"}


def fetch(url, timeout, progress=False):
    req = urllib.request.Request(f"{url}?t={int(time.time())}", headers={"User-Agent": "Steward-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if not progress:
            return r.read()
        total = int(r.headers.get("Content-Length") or 0)
        data = b""
        while True:
            chunk = r.read(16384)
            if not chunk:
                break
            data += chunk
            if total:
                print(f"\r[update] Downloading the update... {len(data) * 100 // total}% "
                      f"({len(data) // 1024} of {total // 1024} KB)", end="", flush=True)
        print("\r[update] Downloading the update... done." + " " * 30)
        return data


def tidy():
    """Older downloads had the start files for every system. Keep only this computer's one."""
    if HERE.name != "app" or not (HERE / "VERSION").exists() or (TOP / ".git").exists():
        return
    extra = START_FILES - {MY_START_FILE}
    if SYSTEM == "Mac" and not (HERE / "start-steward.sh").exists():
        extra.discard("start-steward.sh")  # the Mac start file still needs this one
    if (TOP / "READ ME.txt").exists():
        extra.add("READ ME FIRST.txt")  # its old name
    if not (TOP / MY_START_FILE).exists():
        return
    for name in extra:
        try:
            (TOP / name).unlink(missing_ok=True)
        except OSError:
            pass  # only a leftover, so never mind


def main():
    try:
        import config
        if not getattr(config, "AUTO_UPDATE", True):
            return 0
        base = getattr(config, "UPDATE_URL", "https://steward-ai.codeswap.workers.dev/download/")
    except Exception:
        base = "https://steward-ai.codeswap.workers.dev/download/"

    if not (HERE / "VERSION").exists() and ((HERE / ".git").exists() or (TOP / ".git").exists()):
        return 0  # a copy of the code from GitHub, not the download: update it with git instead

    print("[update] Checking for a newer Steward...")
    mine = (HERE / "VERSION").read_text().strip() if (HERE / "VERSION").exists() else ""
    try:
        latest, zip_hash, *others = fetch(base + "version.txt", 5).decode().split()
        zip_name = "Steward.zip"
        for other in others:  # like "Windows=<fingerprint>"
            system, _, fingerprint = other.partition("=")
            if system == SYSTEM:
                zip_name, zip_hash = f"Steward-{system}.zip", fingerprint
    except Exception:
        print("[update] Couldn't check (offline?). Starting the version you have.")
        return 0
    if latest == mine:
        print("[update] You have the newest version.")
        return 0

    print("[update] A newer Steward is out. Updating (your keys and settings stay)...")
    try:
        data = fetch(base + zip_name, 60, progress=True)
        if hashlib.sha256(data).hexdigest() != zip_hash:
            print("[update] The download looked damaged, so I skipped it. Starting the version you have.")
            return 0
        zf = zipfile.ZipFile(io.BytesIO(data))
    except Exception as e:
        print(f"[update] Couldn't download the update ({type(e).__name__}). Starting the version you have.")
        return 0

    print("[update] Installing the update...")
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
        print(f"[update]   updated {rel.name}")

    if changed & {"requirements.txt", "install_deps.py"}:
        marker = HERE / ".venv" / "steward-installed.txt"
        if marker.exists():
            marker.unlink()  # new parts to install: the start file will do it
            print("[update] This update needs some new parts. They'll download next (a minute or two).")
    print(f"[update] Update finished ({len(changed)} file(s) updated).")
    if changed & (START_FILES | {"app.py"}):  # app.py is his window
        print("[update] Restarting Steward to finish the update...")
        return 3
    return 0


if __name__ == "__main__":
    code = main()
    if code == 0:
        tidy()
    sys.exit(code)
