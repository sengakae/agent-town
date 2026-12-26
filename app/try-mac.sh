#!/bin/bash
# Installs the app from its .dmg, then checks that it starts, shows its page, quits and leaves nothing running.
# For GitHub's Macs: on your own it would replace the installed app.
set -uo pipefail
failed=0
[ -n "${CI:-}" ] || { echo "This is only for GitHub's Macs."; exit 1; }
PAGE=http://127.0.0.1:8765
DATA="$HOME/Library/Application Support/Agent town data"

wait_until() { # what, seconds, command...
  local what=$1 seconds=$2; shift 2
  for _ in $(seq $((seconds * 2))); do "$@" > /dev/null 2>&1 && { echo "ok: $what"; return; }; sleep 0.5; done
  echo "FAILED: $what"; failed=1
  ps -axo pid,ppid,pgid,stat,command | grep -i "[t]own\|[W]ebKit"; lsof +c 0 -nP -iTCP:8765; tail -5 "$DATA/server.log"
}
nothing_runs() { ! pgrep -f "Agent town.app"; }
page_answers() { curl -fs "$PAGE/api/state"; }
page_is_shown() { lsof +c 0 -nP -iTCP:8765 -sTCP:ESTABLISHED | grep -qi "^com.apple.WebKi"; } # names are cut short

hdiutil attach -quiet -nobrowse -mountpoint /tmp/town "$1"
ditto "/tmp/town/Agent town.app" "/Applications/Agent town.app"
hdiutil detach -quiet /tmp/town
wait_until "signature is intact" 1 codesign --verify --deep --strict "/Applications/Agent town.app"

open "/Applications/Agent town.app"
wait_until "server answers" 60 page_answers
sleep 5; screencapture -x screen.png
wait_until "the window shows the server's page" 20 page_is_shown
wait_until "chats are kept in Application Support" 1 test -f "$DATA/town.db"

osascript -e 'quit app "Agent town"'
wait_until "quitting leaves nothing running" 15 nothing_runs

open "/Applications/Agent town.app"
wait_until "it starts again at once" 60 page_answers
pkill -9 -f "Agent town.app/Contents/MacOS"
wait_until "a crash leaves nothing running" 15 nothing_runs
exit $failed
