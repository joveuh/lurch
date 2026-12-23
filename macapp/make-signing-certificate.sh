#!/bin/bash
# Run this once. It makes a certificate for code signing named "Lurch Local Signing" in your login keychain.
# build.sh then signs every build with it, so macOS can tell that a rebuild is the same app.
#   bash macapp/make-signing-certificate.sh
#   bash macapp/make-signing-certificate.sh --keychain <path>    uses that keychain file, for a test
set -euo pipefail

NAME="Lurch Local Signing"       # build.sh looks for the same name
KEYCHAIN=""
case "$#:${1:-}" in
  0:) ;;
  2:--keychain) KEYCHAIN="$2" ;;
  *) echo "Usage: bash macapp/make-signing-certificate.sh [--keychain <path>]" >&2; exit 2 ;;
esac
if [ -n "$KEYCHAIN" ] && [ ! -f "$KEYCHAIN" ]; then
  echo "There is no keychain file at $KEYCHAIN." >&2
  exit 1
fi

# With no --keychain this looks in every keychain build.sh would look in.
if security find-identity -p codesigning ${KEYCHAIN:+"$KEYCHAIN"} | grep -F "\"$NAME\"" >/dev/null; then
  echo "A certificate named \"$NAME\" is already there, so nothing was changed."
  exit 0
fi
if [ -z "$KEYCHAIN" ]; then
  KEYCHAIN="$(security login-keychain | sed -e 's/^[[:space:]]*"//' -e 's/"[[:space:]]*$//')"
fi

umask 077
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

cat > "$WORK/certificate.conf" <<CONF
[req]
distinguished_name = name
x509_extensions = signing
prompt = no
[name]
CN = $NAME
[signing]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
CONF

# macOS's own openssl writes a file that "security import" can read. Newer ones may not.
/usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -config "$WORK/certificate.conf" \
  -keyout "$WORK/private.pem" -out "$WORK/certificate.pem" 2>"$WORK/openssl.log" \
  || { cat "$WORK/openssl.log" >&2; exit 1; }
# This password only protects the file in the temporary folder, which is deleted when the script ends.
ONE_TIME="$(/usr/bin/openssl rand -hex 16)"
/usr/bin/openssl pkcs12 -export -name "$NAME" -inkey "$WORK/private.pem" -in "$WORK/certificate.pem" \
  -passout "pass:$ONE_TIME" -out "$WORK/identity.p12"
security import "$WORK/identity.p12" -k "$KEYCHAIN" -P "$ONE_TIME" -T /usr/bin/codesign >/dev/null

echo "Made a certificate for code signing named \"$NAME\" in $KEYCHAIN. It lasts 10 years."
echo "macOS may ask for your login password once, when the next build uses the certificate. Choose Always Allow."
echo "That build is new to macOS, so switch on Screen Recording and Accessibility once more. Later builds are the same app to macOS."
