"""
Gets a picture ready for Steward's window: one you copied and pasted, or one you chose with Add picture.

The window (app.py) only has the parts that come with Python, which can't read a copied picture. So it runs
this little program with Steward's own Python, and reads the one line of JSON it prints.

    python pasted.py 200           # the picture that was copied, with a preview at most 200 dots wide
    python pasted.py 200 cat.jpg   # only make the preview of this file
"""
import base64
import io
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from vision import is_picture

KEEP_SECONDS = 24 * 60 * 60  # pasted pictures are thrown away after a day
FOLDER = Path(tempfile.gettempdir()) / "steward-pasted"


def copied_files() -> list:
    """Mac only: the file that was copied in Finder. Pillow would give a picture of its icon instead."""
    if sys.platform != "darwin":
        return []
    r = subprocess.run(["osascript", "-e", "POSIX path of (the clipboard as \u00abclass furl\u00bb)"],
                       capture_output=True, encoding="utf-8", errors="replace")
    path = r.stdout.strip()
    return [path] if r.returncode == 0 and Path(path).is_file() else []


def save(picture) -> Path:
    from PIL import Image
    FOLDER.mkdir(mode=0o700, exist_ok=True)
    for old in FOLDER.glob("*.png"):
        try:
            if time.time() - old.stat().st_mtime > KEEP_SECONDS:
                old.unlink()
        except OSError:
            pass  # only a leftover
    if picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info:  # see-through parts become white, not black
        picture = picture.convert("RGBA")
        picture = Image.alpha_composite(Image.new("RGBA", picture.size, "white"), picture)
    path = FOLDER / f"pasted-{time.time_ns()}.png"
    picture.convert("RGB").save(path, compress_level=1)
    return path


def preview(path, size: int) -> str:
    """A small PNG of the picture, as text. Empty if it can't be opened."""
    from PIL import Image, ImageOps
    try:
        with Image.open(path) as picture:
            small = ImageOps.exif_transpose(picture).convert("RGB")
        small.thumbnail((size, size))
        out = io.BytesIO()
        small.save(out, "PNG")
        return base64.b64encode(out.getvalue()).decode()
    except Exception:
        return ""


def copied_picture() -> dict:
    """{"path": ...} of the picture that was copied, or {"problem": what to tell the user}."""
    from PIL import ImageGrab
    try:
        found = copied_files() or ImageGrab.grabclipboard()
    except NotImplementedError:  # Linux without a clipboard program
        return {"problem": "To paste pictures on Linux I need a small program: sudo apt install xclip wl-clipboard"}
    if found is None:
        return {"problem": "There's no picture or text to paste. Copy one first, then try again."}
    if not isinstance(found, list):
        return {"path": str(save(found)), "name": "Pasted picture"}
    pictures = [f for f in found if is_picture(f) and Path(f).is_file()]
    if not pictures:
        return {"problem": "I can only take pictures or text here, not other files."}
    answer = {"path": str(Path(pictures[0])), "name": Path(pictures[0]).name}
    if len(pictures) > 1:
        answer["note"] = f"One picture at a time, please. I took {answer['name']}."
    return answer


def main():
    size, *file = sys.argv[1:]
    answer = {"path": file[0], "name": Path(file[0]).name} if file else copied_picture()
    if answer.get("path"):
        answer["preview"] = preview(answer["path"], int(size))
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
