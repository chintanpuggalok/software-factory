#!/bin/sh
# Second local instance for bidirectional tests (separate identity/data/token file values via env).
set -eu
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
cd "$(dirname "$0")/.."
[ -f .env ] && set -a && . ./.env && set +a
A2A_AGENT_ID=urn:muse:peer:test A2A_AGENT_NAME='Peer Test Agent' \
A2A_PUBLIC_URL=http://127.0.0.1:8766 A2A_PORT=8766 A2A_DATA_DIR="$PWD/data-peer" \
A2A_ALLOWLIST=local-test-agent,urn:muse:chintan:primary exec .venv/bin/python app.py
