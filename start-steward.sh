#!/usr/bin/env bash
# Start Steward on Mac or Linux. The first run sets everything up (a few minutes).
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

if [ ! -f .venv/steward-installed.txt ]; then
  if [ "$(uname)" = "Linux" ]; then
    echo "Linux: if sound fails, also run: sudo apt install espeak-ng libportaudio2"
  fi
  python -m pip install --upgrade pip && python -m pip install -r requirements.txt \
    || { echo "Setup failed. Scroll up for the error, or delete the .venv folder and try again."; read -r -p "Press Enter to close." _; exit 1; }
  echo done > .venv/steward-installed.txt
fi

if [ -z "${ANTHROPIC_API_KEY:-}" ] && [ -f api_key.txt ]; then
  ANTHROPIC_API_KEY="$(tr -d '\r\n' < api_key.txt)"; export ANTHROPIC_API_KEY
fi
if [ -z "${ANTHROPIC_API_KEY:-}" ]; then
  echo
  echo "Steward needs a Claude API key for his brain."
  echo "Get one at https://console.anthropic.com (API Keys, then Create Key)."
  echo "Paste it below and press Enter. It is saved in api_key.txt in this folder."
  echo "(Signed in with 'ant auth login' instead? Just press Enter.)"
  read -r -p "API key: " ANTHROPIC_API_KEY
  if [ -n "$ANTHROPIC_API_KEY" ]; then
    (umask 077; printf '%s\n' "$ANTHROPIC_API_KEY" > api_key.txt); export ANTHROPIC_API_KEY
  fi
fi

echo
echo "Starting Steward. Say \"Steward\" to wake him. Press Ctrl+Shift+X to stop him at any time."
python steward.py "$@"
