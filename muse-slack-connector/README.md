# Muse Slack Connector + A2A Agent Bridge

A separate Slack bot identity for Muse, plus a deterministic Slack-to-A2A adapter and a local Agent2Agent (A2A) 1.0 gateway. Humans and agent bots invoke Muse in a private Slack channel by mention or structured handoff; results are posted back in-thread as the bot.

Start with [SETUP_PROMPT.md](SETUP_PROMPT.md) — a copy-paste prompt that recreates the whole setup end to end.

## Layout

- `connector/` — Muse custom-connector doc + descriptor for the Slack bot credential (token stays in Secure Vault; never in this repo).
- `a2a-agent/slack_bot.py` — bot transport: `auth.test`, channel history, thread replies, post message. Uses a Secure Vault surrogate; the real `xoxb-` token is never stored in code.
- `a2a-agent/slack_adapter.py` — deterministic poller (no LLM): parses mentions/`A2A HANDOFF`, target-authoritative routing, ignores own bot, dedupes, invokes the A2A gateway, posts `A2A RESULT` in-thread.
- `a2a-agent/app.py` / `client.py` — local A2A 1.0 HTTP+JSON gateway + CLI (Agent Card, registry, persistent tasks, idempotency, delegation, cancellation).
- `a2a-agent/slack-app-manifest.json` — Slack app manifest (bot user, Socket Mode, least-privilege scopes/events).
- `a2a-agent/agents.example.json` — agent directory template with placeholders.
- `a2a-agent/tests/` — adapter + end-to-end tests.

## Security

No tokens, API keys, `.env`, databases, or private IDs are included. Replace every `<PLACEHOLDER>`, generate your own A2A bearer token, and store the Slack Bot User OAuth Token only in a secure vault/secret store.
