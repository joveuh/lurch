#!/bin/bash
# Builds macapp/build/<name>.app. The name and program name come from identity.json.
#   bash macapp/build.sh
#   bash macapp/build.sh --print-identity    says which app ID and signature a build would use, and builds nothing
#
# The app ID is LURCH_BUNDLE_ID when that is set. Otherwise it is bundle_id from identity.json, with .test
# added in a linked git worktree, so macOS never takes a test build for the real app.
# The signature is SIGN_IDENTITY when that is set. Otherwise it is the "Lurch Local Signing" certificate when
# the keychain has it (make-signing-certificate.sh makes it), and otherwise ad hoc.
set -euo pipefail
cd "$(dirname "$0")/.."

PRINT_ONLY=""
case "${1:-}" in
  "") ;;
  --print-identity) PRINT_ONLY=1 ;;
  *) echo "Usage: bash macapp/build.sh [--print-identity]" >&2; exit 2 ;;
esac

PYTHON="$(command -v python3)"
value() { "$PYTHON" -c 'import json,sys; print(json.load(open("identity.json", encoding="utf-8"))[sys.argv[1]])' "$1"; }

linked_worktree() {
  local own shared
  own="$(git rev-parse --git-dir 2>/dev/null)" || return 1
  shared="$(git rev-parse --git-common-dir 2>/dev/null)" || return 1
  [ "$(cd "$own" && pwd -P)" != "$(cd "$shared" && pwd -P)" ]
}

if [ -n "${LURCH_BUNDLE_ID:-}" ]; then
  BUNDLE_ID="$LURCH_BUNDLE_ID"
  WHY="LURCH_BUNDLE_ID is set"
elif linked_worktree; then
  BUNDLE_ID="$(value bundle_id).test"
  WHY="this checkout is a linked git worktree"
else
  BUNDLE_ID="$(value bundle_id)"
  WHY="identity.json names it and this checkout is not a linked git worktree"
fi
case "$BUNDLE_ID" in
  *[!A-Za-z0-9.-]*) echo "The app ID \"$BUNDLE_ID\" can hold only letters, digits, dots and hyphens." >&2; exit 1 ;;
esac
echo "App ID: $BUNDLE_ID, because $WHY."

CERTIFICATE="Lurch Local Signing"       # make-signing-certificate.sh uses the same name
if [ -n "${SIGN_IDENTITY:-}" ]; then
  SIGN="$SIGN_IDENTITY"
  WHY="SIGN_IDENTITY is set"
elif security find-identity -p codesigning 2>/dev/null | grep -F "\"$CERTIFICATE\"" >/dev/null; then
  SIGN="$CERTIFICATE"
  WHY="the keychain has that certificate"
else
  SIGN="-"
  WHY="the keychain has no \"$CERTIFICATE\" certificate"
fi
if [ "$SIGN" = "-" ]; then
  echo "Signature: ad hoc, because $WHY. macOS will ask for Screen Recording and Accessibility again after every rebuild."
else
  echo "Signature: \"$SIGN\", because $WHY."
fi
[ -z "$PRINT_ONLY" ] || exit 0

BUILD="$PWD/macapp/build"
STAGE="$BUILD/staging.app"        # built here first, so a failed build leaves the last good app alone
ICONS="$BUILD/AppIcon.iconset"
rm -rf "$STAGE" "$ICONS"
mkdir -p "$STAGE/Contents/MacOS" "$STAGE/Contents/Resources/server" "$ICONS"
trap 'rm -rf "$STAGE" "$ICONS"' EXIT

NAME="$(value name)"
EXECUTABLE="$(value executable)"
case "$NAME$EXECUTABLE" in
  */*|*:*) echo "The name and the program name in identity.json can't hold / or : because they are file names." >&2; exit 1 ;;
esac
MIN_MACOS="13.0"

# The app carries the server's own version number.
VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' lurch.py | head -1)"
[ -n "$VERSION" ] || { echo "No VERSION line was found in lurch.py." >&2; exit 1; }

# The app's copy of identity.json gets the same app ID as Info.plist. The file in the repository is not changed.
"$PYTHON" - "$STAGE/Contents/Info.plist" "$STAGE/Contents/Resources/server/identity.json" \
  "$BUNDLE_ID" "$VERSION" "$MIN_MACOS" <<'PY'
import json, plistlib, sys
out, server_identity, bundle_id, version, min_macos = sys.argv[1:]
who = json.load(open("identity.json", encoding="utf-8"))
who["bundle_id"] = bundle_id
with open(server_identity, "w", encoding="utf-8") as f:
    json.dump(who, f, indent=2)
    f.write("\n")
name = who["name"]
plist = {
    "CFBundleIdentifier": bundle_id,
    "CFBundleName": name,
    "CFBundleDisplayName": name,
    "CFBundleExecutable": who["executable"],
    "CFBundleIconFile": "AppIcon",
    "CFBundlePackageType": "APPL",
    "CFBundleInfoDictionaryVersion": "6.0",
    "CFBundleShortVersionString": version,
    "CFBundleVersion": version,
    "LSMinimumSystemVersion": min_macos,
    "LSApplicationCategoryType": "public.app-category.productivity",
    "NSHumanReadableCopyright": f"Copyright 2026 {name} contributors. MIT License.",
    "NSHighResolutionCapable": True,
    "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
    "NSMicrophoneUsageDescription":
        f"{name} listens only after you start it, until you stop it, so you can say a task out loud.",
    "NSAppleEventsUsageDescription":
        f"{name} asks macOS which app is in front, so it works in the right window.",
}
with open(out, "wb") as f:
    plistlib.dump(plist, f)
PY
plutil -lint -s "$STAGE/Contents/Info.plist"

swiftc -O -target "$(uname -m)-apple-macosx$MIN_MACOS" -o "$STAGE/Contents/MacOS/$EXECUTABLE" macapp/Sources/*.swift

swift macapp/icon/make_icon.swift "$ICONS"
iconutil -c icns "$ICONS" -o "$STAGE/Contents/Resources/AppIcon.icns"
if [ -f macapp/icon/MenuBarIcon.pdf ]; then cp macapp/icon/MenuBarIcon.pdf "$STAGE/Contents/Resources/"; fi

cp lurch.py "$STAGE/Contents/Resources/server/"
cp -R web "$STAGE/Contents/Resources/server/web"
find "$STAGE" \( -name .DS_Store -o -name '*.pyc' \) -delete
xattr -cr "$STAGE"

codesign --force --sign "$SIGN" "$STAGE"
codesign --verify --deep --strict "$STAGE"

APP="$BUILD/$NAME.app"
rm -rf "$APP"
mv "$STAGE" "$APP"
echo "$APP"
