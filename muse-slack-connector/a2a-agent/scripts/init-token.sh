#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  umask 077
  printf 'A2A_BEARER_TOKEN=%s\nA2A_ALLOWLIST=local-test-agent,peer-agent\nA2A_PUBLIC_URL=http://127.0.0.1:8765\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')" > .env
  echo "Created .env with a new bearer token (not printed)."
else echo ".env already exists; leaving it unchanged."; fi
