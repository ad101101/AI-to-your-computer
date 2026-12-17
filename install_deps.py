"""Installs everything Steward needs. The start files run this on the first launch.

Why not just `pip install -r requirements.txt`? Speech-to-text (faster-whisper) also
asks for "onnxruntime", which often has no download yet for the newest Python.
Steward doesn't use the part that needs it, so if it can't be installed we skip it.
"""
import subprocess
import sys


def pip(*args):
    return subprocess.call([sys.executable, "-m", "pip", "install", *args]) == 0


print(f"Using Python {sys.version.split()[0]}")
if not pip("-r", "requirements.txt"):
    sys.exit("Could not install Steward's parts. Scroll up to see which one failed.")

print("\nInstalling speech recognition (faster-whisper)...")
if not pip("faster-whisper>=1.1.0"):
    print("\n*** That red error above is OK. The full version doesn't fit this Python yet, so I'm "
          "installing it without the optional onnxruntime part (Steward doesn't need it). ***\n")
    ok = pip("--no-deps", "faster-whisper>=1.1.0") and pip(
        "ctranslate2>=4.0,<5", "huggingface-hub>=0.21", "tokenizers>=0.13,<1", "av>=11", "tqdm")
    if not ok:
        sys.exit("Speech recognition could not be installed on this Python. "
                 "Install Python 3.13 from https://www.python.org/downloads/ , "
                 "delete the .venv folder, and start Steward again.")

print("\nAll set. (A warning that onnxruntime \"is not installed\" is fine to ignore.)")
