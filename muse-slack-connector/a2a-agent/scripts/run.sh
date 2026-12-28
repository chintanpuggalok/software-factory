#!/bin/sh
set -eu
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
cd "$(dirname "$0")/.."
[ -f .env ] && set -a && . ./.env && set +a
export A2A_PEER_TOKEN="${A2A_PEER_TOKEN:-$A2A_BEARER_TOKEN}"
exec .venv/bin/python app.py
