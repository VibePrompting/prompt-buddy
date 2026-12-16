#!/bin/bash
# Starts the built app, checks that it is still running after a while, takes a picture and stops it.
# Usage: smoke.sh "dist/Prompt Buddy.app" shots
set -u
"$1/Contents/MacOS/Prompt Buddy" --debug >smoke.log 2>&1 &
pid=$!
sleep 15
mkdir -p "$2"
screencapture -x "$2/app.png" || true
if ! kill -0 "$pid" 2>/dev/null; then
  echo "The app has stopped:"
  cat smoke.log
  exit 1
fi
kill "$pid"
echo "The app runs."
cat smoke.log
if grep -q "Traceback" smoke.log; then exit 1; fi
