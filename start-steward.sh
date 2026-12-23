#!/usr/bin/env bash
# Start Steward on Mac or Linux. The first run sets everything up (a few minutes).
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
cd "$(dirname "$0")" || exit 1
[ -f app/steward.py ] && cd app

PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)'; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Steward needs Python 3.10 or newer. Get it from https://www.python.org/downloads/ and run this again."
  [ "$(uname)" = "Darwin" ] && open "https://www.python.org/downloads/"
  read -r -p "Press Enter to close." _; exit 1
fi

# Open Steward's own window. It does all the setting up, so this terminal can close.
# The rest of this file is the old way, in the terminal: for when that can't open, or if you
# start this file with something after its name, like --text.
if [ $# -eq 0 ] && "$PY" app.py --launch; then exit 0; fi

if [ ! -x .venv/bin/python ]; then
  echo "First run: getting Steward ready. This takes a few minutes, once."
  "$PY" -m venv .venv || { echo "Could not create the Python environment."; read -r -p "Press Enter to close." _; exit 1; }
fi
# shellcheck disable=SC1091
source .venv/bin/activate
# Get the newest Steward first. (One line on purpose: this file may be replaced by the update.)
python update.py; if [ $? -eq 3 ]; then exec bash "$SELF" "$@"; fi

if [ ! -f .venv/steward-installed.txt ]; then
  if [ "$(uname)" = "Linux" ]; then
    echo "Linux: if sound fails, also run: sudo apt install espeak-ng libportaudio2"
  fi
  echo "Downloading and installing the parts Steward needs. This can take a few minutes..."
  python -m pip install --upgrade pip && python install_deps.py \
    || { echo "Setup failed. Scroll up for the error, or delete the .venv folder and try again."; read -r -p "Press Enter to close." _; exit 1; }
  echo done > .venv/steward-installed.txt
fi
python make_shortcut.py --first-run

# Keys saved on earlier runs.
[ -z "${GROQ_API_KEY:-}" ] && [ -f groq_key.txt ] && { GROQ_API_KEY="$(tr -d '\r\n' < groq_key.txt)"; export GROQ_API_KEY; }
[ -z "${GEMINI_API_KEY:-}" ] && [ -f gemini_key.txt ] && { GEMINI_API_KEY="$(tr -d '\r\n' < gemini_key.txt)"; export GEMINI_API_KEY; }
[ -z "${ANTHROPIC_API_KEY:-}" ] && [ -f api_key.txt ] && { ANTHROPIC_API_KEY="$(tr -d '\r\n' < api_key.txt)"; export ANTHROPIC_API_KEY; }

open_page() { if [ "$(uname)" = "Darwin" ]; then open "$1"; else xdg-open "$1" >/dev/null 2>&1 || true; fi; }

groq_key() {
  echo "How to get your free Groq key:"
  echo "  1. A web page opens now (console.groq.com)."
  echo "  2. Sign in or make a free account. 'Continue with Google' is the easiest."
  echo "  3. Click 'Create API Key', type any name (like Steward), click Submit."
  echo "  4. Click the Copy button next to the key, then paste it here."
  open_page "https://console.groq.com/keys"
  read -rs -p "Paste your Groq key and press Enter (it stays hidden): " GROQ_API_KEY; echo
  if [ -n "$GROQ_API_KEY" ]; then
    (umask 077; printf '%s\n' "$GROQ_API_KEY" > groq_key.txt); export GROQ_API_KEY
    echo "Groq key saved in groq_key.txt."
  else
    echo skipped > groq_skip.txt
    echo "OK, no Groq for now. (To add it later, delete groq_skip.txt in the app folder.)"
  fi
}

if [ -z "${GROQ_API_KEY:-}" ]; then
  if [ -n "${GEMINI_API_KEY:-}" ] || [ -n "${ANTHROPIC_API_KEY:-}" ]; then
    if [ ! -f groq_skip.txt ]; then
      echo
      echo "NEW: Steward can think with Groq. FREE with a free account, and much faster."
      echo "Your current key stays as the backup."
      read -r -p "Press G then Enter to set up Groq (2 minutes), or just Enter to skip: " PICK
      if [ "$PICK" = "g" ] || [ "$PICK" = "G" ]; then groq_key; else echo skipped > groq_skip.txt; fi
    fi
  else
    echo
    echo "Steward needs a brain. Pick one (you only do this once):"
    echo "  1 = Groq: FREE with a free account. The fastest. (Recommended)"
    echo "  2 = Google Gemini: FREE key, daily limits. Google may use your requests to improve its products."
    echo "  3 = Claude: paid, about 1 to 2 cents a command, the smartest."
    read -r -p "Press 1, 2 or 3, then Enter: " PICK
    if [ "$PICK" = "1" ] || [ -z "$PICK" ]; then groq_key; fi
    if [ "$PICK" = "3" ]; then
      echo "Get a Claude key at https://console.anthropic.com (API Keys, then Create Key)."
      echo "(Signed in with 'ant auth login' instead? Just press Enter.)"
      read -rs -p "API key (hidden): " ANTHROPIC_API_KEY; echo
      if [ -n "$ANTHROPIC_API_KEY" ]; then
        (umask 077; printf '%s\n' "$ANTHROPIC_API_KEY" > api_key.txt); export ANTHROPIC_API_KEY
      fi
    elif [ -z "${GROQ_API_KEY:-}" ]; then
      echo "Opening Google AI Studio. Sign in with Google, click 'Create API key', and copy it."
      open_page "https://aistudio.google.com/apikey"
      while [ -z "${GEMINI_API_KEY:-}" ]; do read -rs -p "Paste your Gemini key here and press Enter (it stays hidden): " GEMINI_API_KEY; echo; done
      (umask 077; printf '%s\n' "$GEMINI_API_KEY" > gemini_key.txt); export GEMINI_API_KEY
    fi
  fi
fi

echo
echo "Starting Steward. Just ask him a question. Press Ctrl+Shift+X to stop him at any time."
python steward.py "$@"
