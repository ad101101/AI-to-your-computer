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

if [ -z "${ANTHROPIC_API_KEY:-}" ] && [ -z "${GEMINI_API_KEY:-}" ]; then
  if [ -f gemini_key.txt ]; then
    GEMINI_API_KEY="$(tr -d '\r\n' < gemini_key.txt)"; export GEMINI_API_KEY
  elif [ -f api_key.txt ]; then
    ANTHROPIC_API_KEY="$(tr -d '\r\n' < api_key.txt)"; export ANTHROPIC_API_KEY
  else
    echo
    echo "Steward needs a brain. Pick one (you only do this once):"
    echo "  1 = Google Gemini: FREE key, daily limits. Google may use your requests to improve its products."
    echo "  2 = Claude: paid, about 1 to 2 cents a command, the smartest."
    read -r -p "Press 1 or 2, then Enter: " PICK
    if [ "$PICK" = "2" ]; then
      echo "Get a Claude key at https://console.anthropic.com (API Keys, then Create Key)."
      echo "(Signed in with 'ant auth login' instead? Just press Enter.)"
      read -rs -p "API key (hidden): " ANTHROPIC_API_KEY; echo
      if [ -n "$ANTHROPIC_API_KEY" ]; then
        (umask 077; printf '%s\n' "$ANTHROPIC_API_KEY" > api_key.txt); export ANTHROPIC_API_KEY
      fi
    else
      echo "Opening Google AI Studio. Sign in with Google, click 'Create API key', and copy it."
      if [ "$(uname)" = "Darwin" ]; then open "https://aistudio.google.com/apikey"; else xdg-open "https://aistudio.google.com/apikey" >/dev/null 2>&1 || true; fi
      while [ -z "${GEMINI_API_KEY:-}" ]; do read -rs -p "Paste your Gemini key here and press Enter (it stays hidden): " GEMINI_API_KEY; echo; done
      (umask 077; printf '%s\n' "$GEMINI_API_KEY" > gemini_key.txt); export GEMINI_API_KEY
    fi
  fi
fi

echo
echo "Starting Steward. Say \"Steward\" to wake him. Press Ctrl+Shift+X to stop him at any time."
python steward.py "$@"
