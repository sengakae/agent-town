#!/bin/bash
# Installs the app from its .dmg, then checks that it starts, shows its page, quits and leaves nothing running.
# For GitHub's Macs: on your own it would replace the installed app.
set -euo pipefail
[ -n "${CI:-}" ] || { echo "This is only for GitHub's Macs."; exit 1; }
PAGE=http://127.0.0.1:8765
DATA="$HOME/Library/Application Support/Agent town data"

wait_until() { # what, seconds, command...
  local what=$1 seconds=$2; shift 2
  for _ in $(seq $((seconds * 2))); do "$@" > /dev/null 2>&1 && { echo "ok: $what"; return; }; sleep 0.5; done
  echo "FAILED: $what"; cat "$DATA/server.log" || true; ps -axo pid,ppid,stat,command | grep -i town || true; exit 1
}
nothing_runs() { ! pgrep -f "Agent town.app"; }
page_answers() { curl -fs "$PAGE/api/state"; }
page_is_shown() { lsof -nP -iTCP:8765 -sTCP:ESTABLISHED | grep -q WebKit; }

hdiutil attach -quiet -nobrowse -mountpoint /tmp/town "$1"
ditto "/tmp/town/Agent town.app" "/Applications/Agent town.app"
hdiutil detach -quiet /tmp/town
codesign --verify --deep --strict "/Applications/Agent town.app" && echo "ok: signature is intact"

open "/Applications/Agent town.app"
wait_until "server answers" 60 page_answers
wait_until "the window shows the server's page" 20 page_is_shown
sleep 3; screencapture -x screen.png || true
test -f "$DATA/town.db" && echo "ok: chats are kept in Application Support"

osascript -e 'quit app "Agent town"'
wait_until "quitting leaves nothing running" 15 nothing_runs

open "/Applications/Agent town.app"
wait_until "it starts again at once" 60 page_answers
pkill -9 -f "Agent town.app/Contents/MacOS"
wait_until "a crash leaves nothing running" 15 nothing_runs
