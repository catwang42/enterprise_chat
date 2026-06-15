#!/usr/bin/env bash
set -euo pipefail

# Generate a local HTTPS certificate for localhost/127.0.0.1 (used e.g. on port 8089)
# Requires mkcert (preferred). If Homebrew shows a "makecert" formula, treat it as mkcert.

echo "[make_https] Checking prerequisites..."

if ! command -v brew >/dev/null 2>&1; then
  echo "[make_https][error] Homebrew not found. Install Homebrew from https://brew.sh and retry." >&2
  exit 1
fi

# Detect mkcert via brew (or a misnamed 'makecert' formula) and PATH
USE_MKCERT=false
if brew list --versions makecert >/dev/null 2>&1; then
  # Some environments may refer to mkcert as 'makecert'. We still invoke 'mkcert'.
  USE_MKCERT=true
elif brew list --versions mkcert >/dev/null 2>&1; then
  USE_MKCERT=true
elif command -v mkcert >/dev/null 2>&1; then
  USE_MKCERT=true
fi

if [ "$USE_MKCERT" != true ]; then
  echo "[make_https][error] Neither 'mkcert' nor a Homebrew 'makecert' formula is installed." >&2
  echo "[make_https][hint] Install with: brew install mkcert" >&2
  exit 1
fi

echo "[make_https] Ensuring local CA is installed (mkcert -install)..."
mkcert -install

CERT_FILE="localhost+2.pem"
KEY_FILE="localhost+2-key.pem"

echo "[make_https] Generating certificate for: localhost, 127.0.0.1, ::1"
mkcert -key-file "$KEY_FILE" -cert-file "$CERT_FILE" localhost 127.0.0.1 ::1

echo "[make_https] Done. Generated files:"
echo "  cert: $CERT_FILE"
echo "  key : $KEY_FILE"
echo
echo "You can now enable HTTPS on localhost (e.g., port 8089) using these files."


