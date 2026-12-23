"""Installs everything Steward needs. The start files and the window run this on the first launch.

It uses uv (https://docs.astral.sh/uv/), which does the same job as pip but many times faster,
because it downloads and unpacks lots of parts at once. If uv can't do it, plain pip does.

Speech-to-text (faster-whisper) also asks for "onnxruntime", which often has no download yet for
the newest Python. Steward doesn't use the part that needs it, so it's always left out.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

WHISPER = "faster-whisper>=1.1.0"
# What faster-whisper needs, without onnxruntime. Only used with pip, which can't leave out one part.
WHISPER_NEEDS = ["ctranslate2>=4.0,<5", "huggingface-hub>=0.21", "tokenizers>=0.13,<1", "av>=11", "tqdm"]


def run(*args) -> bool:
    return subprocess.call([sys.executable, "-m", *args]) == 0


def pip(*args) -> bool:
    return run("pip", "install", "--disable-pip-version-check", *args)


def with_uv() -> bool:
    if not pip("--quiet", "uv"):
        return False
    with tempfile.TemporaryDirectory() as folder:
        leave_out = Path(folder) / "leave-out.txt"
        leave_out.write_text('onnxruntime; python_version < "3"\n')  # so: never
        return run("uv", "pip", "install", "--python", sys.executable, "--override", str(leave_out),
                   "-r", "requirements.txt", WHISPER)


def with_pip() -> bool:
    pip("--upgrade", "pip")
    return pip("-r", "requirements.txt", *WHISPER_NEEDS) and pip("--no-deps", WHISPER)


print(f"Using Python {sys.version.split()[0]}", flush=True)
if not with_uv():
    print("\nThe fast way didn't work, so I'm using the slower one (pip).\n", flush=True)
    if not with_pip():
        sys.exit("Could not install Steward's parts. The lines above say which one failed. If a part has no download "
                 "for this Python, install Python 3.13 from https://www.python.org/downloads/ , "
                 "delete the .venv folder, and start Steward again.")
print("\nAll set.")
