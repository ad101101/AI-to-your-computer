#!/usr/bin/env bash
# Double-click to start Steward on a Mac. (First time: right-click, Open, then Open again.)
cd "$(dirname "$0")" || exit 1
if [ -f app/start-steward.sh ]; then exec bash app/start-steward.sh "$@"; fi
exec bash ./start-steward.sh "$@"
