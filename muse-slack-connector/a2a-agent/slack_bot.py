#!/usr/bin/env python3
"""Muse Slack bot transport via Secure Vault surrogate credential.

The bot token is never stored here; dynamic_credentials places a surrogate
that Muse swaps for the real xoxb token only on approved api.slack.com calls.
"""
from __future__ import annotations
import json, sys, urllib.parse, urllib.request
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

PROVIDER = "custom.slack-muse-bot"
HOST = "slack.com"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused")

def call(method: str, params: dict) -> dict:
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"https://slack.com/api/{method}", data=data, method="POST")
    add_surrogate_to_request(req, PROVIDER, allowed_hosts=[HOST])
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as resp:
        out = read_json_response(resp)
    if not out.get("ok"):
        raise RuntimeError(f"Slack {method} failed: {out.get('error', 'unknown')}")
    return out

def history(channel: str, limit=50) -> list[dict]:
    return call("conversations.history", {"channel": channel, "limit": limit}).get("messages", [])

def replies(channel: str, ts: str) -> list[dict]:
    return call("conversations.replies", {"channel": channel, "ts": ts, "limit": 100}).get("messages", [])

def post(channel: str, text: str, thread_ts: str | None = None) -> dict:
    params = {"channel": channel, "text": text}
    if thread_ts: params["thread_ts"] = thread_ts
    return call("chat.postMessage", params)

def auth_test() -> dict:
    return call("auth.test", {})
