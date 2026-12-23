#!/bin/bash
# Installs Lurch, or updates it: makes the signing certificate once, builds the app, moves it to Applications and opens it.
#   bash install.sh
#   bash install.sh --no-open    the same, and doesn't open the app
# LURCH_INSTALL_FOLDER=<folder> installs there and not in /Applications.
set -euo pipefail
cd "$(dirname "$0")"

OPEN=1
case "$#:${1:-}" in
  0:) ;;
  1:--no-open) OPEN="" ;;
  *) echo "Usage: bash install.sh [--no-open]" >&2; exit 2 ;;
esac
stop() { echo "$1" >&2; exit 1; }

# -- what the build needs. Everything is checked before anything changes.
[ "$(uname -s)" = Darwin ] || stop "Lurch works only on a Mac."
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 15 ] || stop "Lurch needs macOS 15 or newer. This Mac has $(sw_vers -productVersion)."
xcode-select -p >/dev/null 2>&1 \
  || stop "Apple's command line tools are missing. Run \"xcode-select --install\", wait until it's done, and run this again."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null \
  || stop "Lurch needs Python 3.10 or newer. Install it from https://www.python.org/downloads/macos/, open a new Terminal window and run this again."

value() { python3 -c 'import json,sys; print(json.load(open("identity.json", encoding="utf-8"))[sys.argv[1]])' "$1"; }
NAME="$(value name)"
EXECUTABLE="$(value executable)"
FOLDER="${LURCH_INSTALL_FOLDER:-/Applications}"
[ -d "$FOLDER" ] || stop "There is no folder at $FOLDER."
[ -w "$FOLDER" ] || stop "You can't write to $FOLDER. Run this from an administrator account, or set LURCH_INSTALL_FOLDER to a folder of your own."
FOLDER="$(cd "$FOLDER" && pwd -P)"
APP="$FOLDER/$NAME.app"
app_id() { plutil -extract CFBundleIdentifier raw -o - "$1/Contents/Info.plist" 2>/dev/null || true; }

# -- the certificate and the build. The installed app is not touched until the build has worked.
if [ -z "${SIGN_IDENTITY:-}" ]; then bash macapp/make-signing-certificate.sh; fi
echo "Building $NAME. If macOS asks for your login password, type it and choose Always Allow."
bash macapp/build.sh
BUILT="$(pwd -P)/macapp/build/$NAME.app"
if [ -e "$APP" ] && [ "$(app_id "$APP")" != "$(app_id "$BUILT")" ]; then
  stop "$APP is another app, so it was left alone. The new build is at $BUILT."
fi

# -- the swap. The old copy waits in a temporary folder, and it comes back if the move fails.
running() {
  ps -axo pid=,command= | awk -v a="$APP/Contents/MacOS/$EXECUTABLE" -v b="$BUILT/Contents/MacOS/$EXECUTABLE" \
    '{ pid = $1; sub(/^ *[0-9]+ /, ""); if (index($0 " ", a " ") == 1 || index($0 " ", b " ") == 1) print pid }'
}
PIDS="$(running)"
if [ -n "$PIDS" ]; then
  echo "Closing the $NAME that is running."
  kill $PIDS 2>/dev/null || true
  for _ in $(seq 20); do [ -n "$(running)" ] || break; sleep 0.5; done
  [ -z "$(running)" ] || stop "$NAME didn't close. Quit it from its menu bar icon and run this again."
  sleep 4                        # its server ends a moment later and frees the port
fi
OLD="$(mktemp -d)"
trap 'rm -rf "$OLD"' EXIT
if [ -e "$APP" ]; then mv "$APP" "$OLD/previous"; fi
if ! mv "$BUILT" "$APP"; then
  rm -rf "$APP"
  if [ -e "$OLD/previous" ]; then mv "$OLD/previous" "$APP"; fi
  stop "The new $NAME could not be moved to $FOLDER. If a copy was there before, it is back."
fi

echo "$NAME is installed at $APP."
# The app looks in these folders too (tool_path in lurch.py).
if ! PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin" command -v peekaboo >/dev/null 2>&1; then
  echo "$NAME also needs Peekaboo to see the screen and click: brew install openclaw/tap/peekaboo"
fi
if [ -n "$OPEN" ]; then open "$APP"; fi
