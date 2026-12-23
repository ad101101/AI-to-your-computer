"""
Steward's eyes: look at a picture file and answer a question about it.

You give Steward a picture by dragging the file into his window (or typing its path),
or by asking about "my latest screenshot". The picture is sent to a free AI that
can see images: Groq first (if you have a Groq key), then Google Gemini, then Claude.
"""
import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import config

PICTURE_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic"}

ASK = ("Look carefully at this picture and answer the question below in plain, spoken-style sentences "
       "(no markdown, no lists). Be specific: name what you see, read out any important text, "
       "and keep it under about 120 words unless more detail is clearly needed.\n\nQuestion: {q}")

# The picture the user gave most recently (dragged in or typed), so follow-up questions work.
last_picture = None


def is_picture(path) -> bool:
    return Path(path).suffix.lower() in PICTURE_TYPES


def find_picture_in(text: str):
    """If the text contains the path of a picture file that exists, return (path, text_without_it)."""
    # Dragging a file into a Windows window pastes its path, in quotes if it has spaces.
    candidates = re.findall(r'"([^"]+)"|\'([^\']+)\'', text)
    candidates = [a or b for a, b in candidates]
    # Unquoted paths: C:\...\x.png, ~/..., /home/.../x.jpg (no spaces)
    candidates += re.findall(r"((?:[A-Za-z]:[\\/]|~[\\/]|/)\S+)", text)
    for c in candidates:
        p = Path(os.path.expandvars(os.path.expanduser(c.strip()))).resolve()
        if is_picture(p) and p.is_file():
            rest = text.replace(f'"{c}"', " ").replace(f"'{c}'", " ").replace(c, " ")
            return p, re.sub(r"\s+", " ", rest).strip(" ,.")
    return None


def newest_picture(kind="screenshot"):
    """The most recent picture in the usual places (Screenshots, Desktop, Downloads, Pictures)."""
    home = Path.home()
    folders = [home / "Pictures" / "Screenshots", home / "OneDrive" / "Pictures" / "Screenshots",
               home / "Desktop", home / "OneDrive" / "Desktop"]
    if kind != "screenshot":
        folders += [home / "Downloads", home / "Pictures", home / "OneDrive" / "Pictures"]
    best = None
    for folder in folders:
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            if f.is_file() and is_picture(f):
                if kind == "screenshot" and folder.name != "Screenshots" and "screen" not in f.name.lower():
                    continue
                if best is None or f.stat().st_mtime > best.stat().st_mtime:
                    best = f
    return best


def _prepare(path: Path):
    """Shrink the picture (big photos are slow and can be too large to send) and return (bytes, mime)."""
    try:
        from PIL import Image, ImageOps
        img = Image.open(path)
        img = ImageOps.exif_transpose(img)  # phone photos: turn them the right way up
        img = img.convert("RGB")
        img.thumbnail((1600, 1600))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        return buf.getvalue(), "image/jpeg"
    except ImportError:
        pass  # Pillow missing: send the file as it is
    except Exception as e:
        raise ValueError(f"I couldn't open {path.name} as a picture ({e}).")
    data = path.read_bytes()
    if len(data) > 3_500_000:
        raise ValueError("That picture is too large to send. Install Pillow (pip install pillow) "
                         "so I can shrink it first.")
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp", ".gif": "image/gif"}.get(path.suffix.lower())
    if not mime:
        raise ValueError(f"I can't read {path.suffix} pictures without Pillow (pip install pillow).")
    return data, mime


def _clean(text: str) -> str:
    # Some models (e.g. Qwen) write their private thinking in <think> tags: drop it.
    return re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.S).strip()


def _ask_groq(data, mime, question):
    url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    body = {"model": getattr(config, "GROQ_VISION_MODEL", "qwen/qwen3.8-27b"), "max_completion_tokens": 800,
            "reasoning_effort": "none", "messages": [
        {"role": "user", "content": [{"type": "text", "text": ASK.format(q=question)},
                                     {"type": "image_url", "image_url": {"url": url}}]}]}
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",
                                 data=json.dumps(body).encode(), headers={
                                     "Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
                                     "Content-Type": "application/json", "User-Agent": "Steward"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return _clean(json.load(r)["choices"][0]["message"].get("content"))


def _ask_gemini(data, mime, question):
    from google import genai
    from google.genai import types
    client = genai.Client(http_options=types.HttpOptions(api_version="v1beta", timeout=45_000))
    r = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=[types.Part.from_bytes(data=data, mime_type=mime), ASK.format(q=question)])
    return _clean(r.text)


def _ask_claude(data, mime, question):
    import anthropic
    r = anthropic.Anthropic().messages.create(
        model=getattr(config, "CLAUDE_VISION_MODEL", "claude-haiku-5-5"), max_tokens=1024,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": mime,
                                         "data": base64.b64encode(data).decode()}},
            {"type": "text", "text": ASK.format(q=question)}]}])
    return _clean("".join(b.text for b in r.content if b.type == "text"))


def look(path, question="What is in this picture?") -> str:
    """Answer a question about a picture file. Returns the answer, or raises with a plain reason."""
    path = Path(path)
    data, mime = _prepare(path)
    question = question or "What is in this picture?"
    helpers = []
    if os.environ.get("GROQ_API_KEY"):
        helpers.append(("Groq", _ask_groq))
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        helpers.append(("Gemini", _ask_gemini))
    if os.environ.get("ANTHROPIC_API_KEY"):
        helpers.append(("Claude", _ask_claude))
    if not helpers:
        raise RuntimeError("No AI key is set up that can look at pictures (Groq, Gemini or Claude).")
    print(f"  [eyes] Looking at {path.name} ({len(data) // 1024} KB)...")
    problems = []
    for name, ask in helpers:
        try:
            start = time.time()
            answer = ask(data, mime, question)
            if answer:
                print(f"  [eyes] {name} answered in {time.time() - start:.1f}s.")
                return answer
            problems.append(f"{name} gave an empty answer")
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:200]
            print(f"  [eyes] {name}: error {e.code} {detail}")
            problems.append(f"{name} error {e.code}")
        except Exception as e:
            print(f"  [eyes] {name}: {type(e).__name__}: {e}")
            problems.append(f"{name}: {type(e).__name__}")
    raise RuntimeError("No picture-reading AI could answer just now (" + "; ".join(problems) + ").")
