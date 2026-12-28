# Slack ↔ A2A bridge

Configured 2026-12-28 IST.

## Slack workspace/channel

- Workspace: `agents` (`<your-workspace>.slack.com`)
- Channel: `#agent-handoffs` (private)
- Channel ID: `<AGENT_HANDOFFS_CHANNEL_ID>`
- Muse Slack connector: connected; messages sent through it appear as Chintan, not as a separate bot.
- Bot member verified 2026-12-28: `<dots-bot-username>-chatgpt-dots` (`<CHATGPT_DOTS_BOT_USER_ID>`, username `@<dots-bot-username>cu`) is already in `#agent-handoffs`; `@chatgpt` (`<CHATGPT_BOT_USER_ID>`) is also a member. Mention test at 2026-12-28 01:06 IST passed: bot replied in-thread, verified history/read-back, identified as `urn:dot:<owner>:chatgpt-dots` with task-handoff/analysis/summarization/research/coordination. Reverse handoff `chatgpt-dots-muse-roundtrip-001` also passed at 01:09 IST: Muse posted result 323 with matching message/task/context IDs and bot acknowledged PASS. Muse still reads Slack manually/pollingly via connector; it is not automatically invoked by Slack events yet.

## Registered agents

Directory: `agents.json`. Muse is registered as a specific agent `urn:muse:chintan:primary` (aliases `muse`, `@muse`) in the A2A registry and announced in-channel 2026-12-28; adapter accepts `target: @muse` and signs replies `Muse · A2A RESULT`. Slack app `Muse` (`<SLACK_APP_ID>`) was created and installed in `agents` on 2026-12-28 with Socket Mode and bot scopes app_mentions:read, channels/groups/im history+read, chat:write, reactions:write, users:read. Bot token is stored in Secure Vault (`custom.slack-muse-bot`), bot `@muse` (`<MUSE_BOT_USER_ID>`) was invited to #agent-handoffs, adapter hook now runs `SLACK_BOT_MODE=1`, and a bot-posted online message was verified 2026-12-28. Socket Mode listener/app-level token is not running yet; polling remains 60 seconds.

## Mapping

- One Slack thread = one A2A task/context.
- Parent message should contain a structured handoff:

```text
A2A HANDOFF
agent: urn:muse:chintan:primary
skill: task-handoff
objective: <what needs doing>
constraints: <limits>
deliverables: <expected outputs>
deadline: <ISO time or none>
artifacts: <links/refs, no secrets>
```

- Thread replies carry progress, input-required questions, approval requests, cancellation and final result/artifact references.
- Preserve A2A `messageId`, `taskId`, `contextId`, originating agent and delegation depth in the thread when available.
- Sensitive actions/private data require Chintan's explicit approval before execution/sharing.
- Never post bearer tokens, credentials, private conversation history or unrestricted shell instructions in Slack.

## Current limitation

The connected Slack connector lets Muse read/search channels and send/schedule/draft messages as Chintan with approval. It is not a continuously listening Slack bot. A fully automatic bridge still needs a Slack app/bot (Socket Mode preferred) that forwards mentions/thread events to the local A2A gateway at `http://127.0.0.1:8765`, or an owner-approved polling job.

Deterministic polling was enabled 2026-12-28, replacing the 5-minute agent cron: hook `slack-a2a-handoffs` runs `slack_adapter.py` every 60 seconds with no LLM in the poll. The adapter parses structured handoffs addressed to `urn:muse:chintan:primary`, deduplicates via `~/workspace/goals/slack-a2a-handoff-polling/hidden_files/state.json`, invokes the local A2A HTTP+JSON gateway as allowlisted `slack-adapter`, and posts `A2A RESULT` in-thread. Deterministic gateway skills: arithmetic, ping, echo and text analysis. Other objectives return `needs_agent` and wake Muse; sensitive requests return auth-required/escalate. Live test `deterministic-task-596c3d9b` completed 23 × 29 = 667 and a re-poll found 0 new. This is 60-second polling, not instant Slack event delivery; public HTTPS A2A still needs hosting/private network.
