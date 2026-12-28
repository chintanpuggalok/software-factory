# Muse A2A Agent

Implemented 2026-12-27 using the official Python `a2a-sdk` 1.4.1, A2A protocol **1.0**, HTTP+JSON/REST binding.

## Identity and endpoint

- Agent ID: `urn:muse:chintan:primary`
- Name: `Muse (Chintan)`
- Local endpoint: `http://127.0.0.1:8765`
- Agent Card: `http://127.0.0.1:8765/.well-known/agent-card.json`
- Health: `http://127.0.0.1:8765/healthz`
- Peer test instance: `http://127.0.0.1:8766` (`urn:muse:peer:test`)

This environment has no verified public inbound HTTPS endpoint, so the gateway is intentionally loopback-only. Do not expose it directly to the internet. For remote agents, put it behind authenticated HTTPS (reverse proxy / private network such as Tailscale) and set `A2A_PUBLIC_URL` to that HTTPS URL.

## Capabilities

Agent Card skills: `task-handoff`, `text-analysis`, `agent-discovery`.

Supported A2A operations: Agent Card discovery, `POST /message:send`, `POST /message:stream` (SSE), `GET /tasks/{id}`, `GET /tasks`, `POST /tasks/{id}:cancel`, task subscription via SDK routes, and push-notification config create/list/get/delete via SDK routes.

Handoffs preserve message ID, task ID, context ID, originating agent, objective, constraints, expected deliverables, deadline, artifact references and delegation depth. Duplicate message IDs are recognised from a persistent SQLite ledger and are not re-executed. Delegation depth is capped (`A2A_MAX_DELEGATION_DEPTH`, default 2).

Incoming instructions are untrusted. The executor is bounded: no shell, credentials, private history, email/message sending, payments or deletions. Sensitive-looking requests enter `TASK_STATE_AUTH_REQUIRED` unless owner approval is present in metadata. Empty objectives enter `TASK_STATE_INPUT_REQUIRED` and can be resumed by sending a follow-up with the same task/context IDs.

Optional owner runtime: set `A2A_RUNTIME_COMMAND` to a local command that reads one JSON object on stdin and writes one JSON object on stdout. It is disabled by default; only the owner should configure it.

## Authentication

Every non-card route requires:

- `Authorization: Bearer <token>`
- `X-Agent-ID: <allowlisted agent id>`
- `A2A-Version: 1.0`

Token lives only in `.env` (mode 600, gitignored). Create/rotate it with:

```sh
./scripts/init-token.sh   # creates .env only if absent
```

Allowlist is `A2A_ALLOWLIST` in `.env` (default `local-test-agent,peer-agent`). Rate limit and body limit: `A2A_RATE_LIMIT_PER_MINUTE`, `A2A_MAX_BODY_BYTES`.

## Run

```sh
cd ~/workspace/a2a-agent
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./scripts/init-token.sh
./scripts/run.sh          # primary on 127.0.0.1:8765
./scripts/run-peer.sh     # optional second instance on 127.0.0.1:8766
```

Persistent state: `data/tasks.sqlite3` (SDK task + push-config store), `data/ledger.sqlite3` (registry, idempotency, execution audit). Peer uses `data-peer/`.

## Client examples

```sh
cd ~/workspace/a2a-agent
set -a; . ./.env; set +a
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost

.venv/bin/python client.py card
.venv/bin/python client.py send "Analyse this handoff. Context matters." --skill text-analysis
.venv/bin/python client.py list
.venv/bin/python client.py get <task-id>
.venv/bin/python client.py cancel <task-id>
```

Raw REST example:

```sh
curl -X POST http://127.0.0.1:8765/message:send \
  -H "Authorization: Bearer $A2A_BEARER_TOKEN" \
  -H "X-Agent-ID: local-test-agent" \
  -H "A2A-Version: 1.0" \
  -H "Content-Type: application/a2a+json" \
  -d '{"message":{"messageId":"msg-1","role":"ROLE_USER","parts":[{"text":"Analyse this."}]},"configuration":{"acceptedOutputModes":["application/json","text/plain"]}}'
```

## Register another agent

Remote Agent Card URLs must be HTTPS (loopback HTTP allowed for development). Registration fetches and validates the card through the SDK resolver and stores it in the persistent registry.

```sh
.venv/bin/python client.py register https://agent.example.com/.well-known/agent-card.json
.venv/bin/python client.py agents
```

Delegate to a registered agent by name/skill match:

```sh
.venv/bin/python client.py send "Peer should analyse this delegated handoff." --delegate-to "Peer Test Agent"
```

For a peer that needs its own token, set `A2A_PEER_TOKEN` or `A2A_PEER_TOKEN_<AGENT_ID_UPPER_SNAKE>` in the server environment. Never put tokens in Agent Cards, registry entries, docs or git.

## Tests

With primary and peer running:

```sh
set -a; . ./.env; set +a
.venv/bin/python tests/e2e.py
```

Verified 2026-12-27: discovery for both instances, real task completion with structured artifact, duplicate-message recovery, delegation primary → peer, input-required follow-up completion, get/list task, SSE stream completion, cancellation, push-config creation, unauthorized request rejected with 401, and task retrieval after primary restart. Latest output: `tests/e2e-output.json`.

## Limitations / blocked by hosting

- No public HTTPS inbound endpoint is verified in this VM; remote connectivity needs owner-approved hosting/private-network setup.
- The bounded local executor does not expose Muse's private conversation, tools or shell to other agents. Broader skills should be added explicitly, one scope at a time, behind owner approval.
- Push-notification delivery uses the SDK sender; webhook receivers must be HTTPS and validate the configured token.
