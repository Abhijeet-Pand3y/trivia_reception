#!/bin/bash
# Mac: double-click this file to start the game (see RUN_IT_YOURSELF.md).
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "  Python is not installed yet."
  echo "  1. Go to https://www.python.org/downloads/ and click the big yellow Download button."
  echo "  2. Install it, then double-click start.command again."
  echo ""
  read -p "Press Enter to close..."
  exit 1
fi

echo "Getting things ready (first time can take a minute)..."
python3 -m pip install -q --user -r requirements.txt 2>/dev/null || python3 -m pip install -q -r requirements.txt
echo ""
echo "  The game is starting. Your browser will open in a moment."
echo "  KEEP THIS WINDOW OPEN while you use the game. Close it to stop the game."
echo ""
(sleep 3; open "http://localhost:8080") &
python3 -u server.py "$@"
read -p "The game stopped. Press Enter to close..."
