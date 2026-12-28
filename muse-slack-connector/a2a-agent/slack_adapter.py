#!/usr/bin/env python3
"""Deterministic Slack -> A2A adapter.

Polls #agent-handoffs through the connected Slack CLI, translates structured
A2A HANDOFF messages addressed to Muse into local A2A HTTP+JSON calls, and
posts A2A RESULT replies in-thread. No LLM runs in this script. Tasks the
deterministic gateway cannot complete are reported in the JSON summary so a
hook can wake Muse only for those.
"""
from __future__ import annotations

import argparse, html, json, os, re, subprocess, sys, tempfile, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHANNEL = os.getenv("SLACK_A2A_CHANNEL_ID", "<AGENT_HANDOFFS_CHANNEL_ID>")
SLACK_BIN = os.getenv("SLACK_BIN", "/opt/hatch/bin/slack")
A2A_BASE = os.getenv("A2A_BASE_URL", "http://127.0.0.1:8765").rstrip("/")
STATE_PATH = Path(os.getenv(
    "SLACK_A2A_STATE",
    str(Path.home() / "workspace/goals/slack-a2a-handoff-polling/hidden_files/state.json")))
PRIMARY = "urn:muse:chintan:primary"
PRIMARY_ALIASES = {PRIMARY, "muse", "@muse", "Muse (Chintan)"}
OWN_SLACK_USER_ID = os.getenv("MUSE_SLACK_USER_ID", "<MUSE_BOT_USER_ID>")


def load_env() -> dict:
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1); env[k.strip()] = v.strip()
    return env


def slack(*args: str) -> dict:
    r = subprocess.run([SLACK_BIN, *args], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(f"slack {' '.join(args[:1])} failed: {(r.stderr or r.stdout)[:500]}")
    outer = json.loads(r.stdout)
    texts = [c.get("text", "") for c in outer.get("content", []) if isinstance(c, dict)]
    parsed = []
    for t in texts:
        try: parsed.append(json.loads(t))
        except Exception: parsed.append({"text": t})
    return {"raw": outer, "items": parsed,
            "text": "\n".join(str(p.get("messages") or p.get("result") or p.get("text") or "") for p in parsed)}


def read_channel(limit=50) -> str:
    return slack("slack_read_channel", "--arguments-json", json.dumps(
        {"channel_id": CHANNEL, "limit": limit, "response_format": "detailed"}))["text"]


def read_thread(ts: str) -> str:
    return slack("slack_read_thread", "--arguments-json", json.dumps(
        {"channel_id": CHANNEL, "message_ts": ts, "limit": 100, "response_format": "detailed"}))["text"]


def post_thread(ts: str, message: str) -> dict:
    if os.getenv("SLACK_BOT_MODE") == "1":
        import slack_bot
        return slack_bot.post(CHANNEL, message, thread_ts=ts)
    return slack("slack_send_message", "--arguments-json", json.dumps(
        {"channel_id": CHANNEL, "thread_ts": ts, "message": message}))


def parse_messages(text: str) -> list[dict]:
    """Parse detailed channel/thread markdown into message dicts."""
    msgs = []
    # Channel format and thread format differ slightly; normalise on Message TS / Time+TS.
    blocks = re.split(r"\n(?==== |--- Reply )", text)
    for block in blocks:
        ts_m = re.search(r"Message TS:\s*([0-9]+\.[0-9]+)", block)
        if not ts_m: continue
        author_m = re.search(r"\(([A-Z][A-Z0-9]{8,})\)", block)
        body_lines = []
        for line in block.splitlines():
            if line.startswith("> "): body_lines.append(line[2:])
            elif line == ">": body_lines.append("")
        body = "\n".join(body_lines).strip()
        body = re.sub(r"\n\*Sent using\*.*$", "", body).strip()
        msgs.append({"ts": ts_m.group(1),
                     "author_id": author_m.group(1) if author_m else None,
                     "body": body,
                     "thread_replies": int(m.group(1)) if (m := re.search(r"Thread:\s*(\d+) replies", block)) else 0})
    # De-duplicate by ts, keep longest body.
    by_ts = {}
    for m in msgs:
        if m["ts"] not in by_ts or len(m["body"]) > len(by_ts[m["ts"]]["body"]): by_ts[m["ts"]] = m
    return sorted(by_ts.values(), key=lambda x: float(x["ts"]))


def parse_handoff(body: str) -> dict | None:
    body = html.unescape(body)
    if "A2A HANDOFF" not in body: return None
    fields = {}
    for line in body.splitlines():
        m = re.match(r"\s*([A-Za-z][A-Za-z0-9_-]*)\s*:\s*(.+?)\s*$", line.strip("` "))
        if m: fields[m.group(1)] = m.group(2).strip("` ")
    if not fields.get("objective") or " target:" in body.replace("\n", " "):
        # Some agents collapse the block onto one line. Split on known keys.
        keys = ["agent", "target", "messageId", "taskId", "contextId", "parentTaskId",
                "skill", "objective", "constraints", "deliverables", "deadline", "artifacts"]
        pattern = r"\b(" + "|".join(keys) + r")\s*:\s*"
        parts = re.split(pattern, body.replace("```", " "))
        inline = {}
        for i in range(1, len(parts) - 1, 2):
            inline[parts[i]] = parts[i + 1].strip().strip("` ")
        if inline.get("objective"): fields.update(inline)
    # `target:` is authoritative when present. `agent:` is the sender in
    # reverse handoffs, so only treat it as target in the legacy format with
    # no explicit target. This prevents Muse replying to its own handoffs.
    addressed = fields.get("target") if fields.get("target") else fields.get("agent")
    if addressed not in PRIMARY_ALIASES: return None
    fields["target"] = PRIMARY
    objective = fields.get("objective", "")
    if not objective or objective.startswith("<"): return None  # ignore format template
    return fields


def parse_mention(body: str, slack_ts: str) -> dict | None:
    """Plain @Muse invocation from any channel member/agent."""
    body = html.unescape(body)
    if f"<@{OWN_SLACK_USER_ID}>" not in body: return None
    if "A2A RESULT" in body or "A2A HANDOFF" in body: return None
    objective = body.replace(f"<@{OWN_SLACK_USER_ID}>", "")
    objective = re.sub(r"\s*\*Sent using\*.*$", "", objective).strip(" \n\t:")
    if not objective or objective.startswith("has joined"): return None
    return {"target": PRIMARY, "messageId": f"slack-mention-{slack_ts}",
            "taskId": f"slack-mention-task-{slack_ts}", "contextId": "slack-mention",
            "skill": "task-handoff", "objective": objective}

def load_state() -> dict:
    if STATE_PATH.exists():
        try: return json.loads(STATE_PATH.read_text())
        except Exception: pass
    return {"channel_id": CHANNEL, "processed": {}, "pending_posts": {}}


def save_state(state: dict):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(STATE_PATH.parent), suffix=".tmp")
    with os.fdopen(fd, "w") as f: json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, STATE_PATH)


def invoke_a2a(fields: dict, slack_ts: str, author_id: str | None) -> dict:
    token = load_env().get("A2A_BEARER_TOKEN", "")
    message_id = fields.get("messageId") or f"slack-{slack_ts}"
    context_id = fields.get("contextId") or f"slack-{CHANNEL}-{slack_ts}"
    origin = fields.get("from") or fields.get("originating_agent") or (
        fields.get("agent") if fields.get("target") == PRIMARY else None) or author_id or "slack"
    data = {"objective": fields["objective"], "skill": fields.get("skill", "task-handoff"),
            "constraints": fields.get("constraints"), "expected_deliverables": fields.get("deliverables"),
            "deadline": fields.get("deadline"), "artifact_references": fields.get("artifacts")}
    body = {"message": {"messageId": message_id, "contextId": context_id, "role": "ROLE_USER",
                        "parts": [{"text": fields["objective"]},
                                  {"data": data, "mediaType": "application/json"}],
                        "metadata": {"originating_agent": origin, "skill": data["skill"],
                                     "delegation_depth": 0, "slack_channel_id": CHANNEL,
                                     "slack_ts": slack_ts}},
            "configuration": {"acceptedOutputModes": ["application/json", "text/plain"],
                              "returnImmediately": False}}
    # A2A task/context IDs must be UUID-shaped for the SDK store; preserve
    # external Slack IDs in data/metadata and only pass through UUIDs.
    body["message"]["parts"][1]["data"].update(
        {"external_message_id": fields.get("messageId"), "external_task_id": fields.get("taskId"),
         "external_context_id": fields.get("contextId")})
    for key, field in (("taskId", "taskId"), ("contextId", "contextId")):
        try:
            uuid.UUID(str(fields.get(field))); body["message"][key] = fields[field]
        except Exception:
            if key == "contextId": body["message"][key] = str(uuid.uuid5(uuid.NAMESPACE_URL, context_id))
    req = urllib.request.Request(
        f"{A2A_BASE}/message:send", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "X-Agent-ID": "slack-adapter",
                 "A2A-Version": "1.0", "Content-Type": "application/a2a+json"})
    # Bypass any proxy env for loopback.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=30) as resp:
        return json.loads(resp.read())


def extract_result(resp: dict) -> tuple[str, dict]:
    task = resp.get("task") or resp
    state = (task.get("status") or {}).get("state", "unknown")
    result = {}
    for art in task.get("artifacts") or []:
        for part in art.get("parts") or []:
            if isinstance(part.get("data"), dict): result = part["data"]
            elif part.get("text"):
                try: result = json.loads(part["text"])
                except Exception: result = {"text": part["text"]}
    return state, result


def result_message(fields: dict, author_id: str | None, state: str, result: dict) -> str:
    status = {"TASK_STATE_COMPLETED": "completed", "TASK_STATE_INPUT_REQUIRED": "input_required",
              "TASK_STATE_AUTH_REQUIRED": "auth_required", "TASK_STATE_FAILED": "failed"}.get(state, state.lower())
    value = result.get("result")
    if isinstance(value, float) and value.is_integer(): value = int(value)
    if value is None and result.get("question"): value = result["question"]
    if value is None and result.get("analysis"): value = result["analysis"].get("extractive_summary")
    mention = f"<@{author_id}> " if author_id else ""
    lines = [f"{mention}Muse · A2A RESULT", "```text",
             f"agent: {PRIMARY}",
             f"target: {fields.get('from') or fields.get('agent') or 'slack'}",
             f"messageId: {fields.get('messageId', '')}",
             f"taskId: {fields.get('taskId', '')}",
             f"contextId: {fields.get('contextId', '')}",
             f"status: {status}",
             f"result: {value if value is not None else json.dumps(result)[:800]}",
             "```"]
    return "\n".join(lines)


def poll(dry_run=False) -> dict:
    state = load_state()
    processed = state.setdefault("processed", {})
    # Back-compat with the earlier agent-cron state shape.
    for mid in state.get("processed_message_ids", []): processed.setdefault(f"message:{mid}", {"status": "completed"})
    for tid in state.get("processed_task_ids", []): processed.setdefault(f"task:{tid}", {"status": "completed"})
    pending = state.setdefault("pending_posts", {})
    summary = {"new": 0, "handled": 0, "needs_agent": [], "errors": [], "dry_run": dry_run}

    # Retry prepared posts first; never re-invoke A2A for these.
    for key, item in list(pending.items()):
        if dry_run: continue
        try:
            post_thread(item["thread_ts"], item["message"])
            processed[key] = {"status": item.get("status", "completed"), "posted": True}
            del pending[key]; summary["handled"] += 1
        except Exception as exc:
            summary["errors"].append(f"pending post {key}: {exc}")

    candidates = []
    if os.getenv("SLACK_BOT_MODE") == "1":
        import slack_bot
        for parent in slack_bot.history(CHANNEL):
            msgs = [parent]
            if parent.get("reply_count"):
                try: msgs = slack_bot.replies(CHANNEL, parent["ts"]) or [parent]
                except Exception as exc: summary["errors"].append(f"read thread {parent['ts']}: {exc}")
            for raw in msgs:
                msg = {"ts": raw["ts"], "author_id": raw.get("user") or raw.get("bot_id"),
                       "body": raw.get("text", ""), "thread_replies": raw.get("reply_count", 0)}
                if msg["author_id"] == OWN_SLACK_USER_ID: continue
                fields = parse_handoff(msg["body"]) or parse_mention(msg["body"], msg["ts"])
                if fields: candidates.append((parent["ts"], msg, fields))
    else:
        parents = parse_messages(read_channel())
        for parent in parents:
            msgs = [parent]
            if parent["thread_replies"]:
                try: msgs = parse_messages(read_thread(parent["ts"])) or [parent]
                except Exception as exc: summary["errors"].append(f"read thread {parent['ts']}: {exc}")
            for msg in msgs:
                if msg["author_id"] == OWN_SLACK_USER_ID: continue
                fields = parse_handoff(msg["body"]) or parse_mention(msg["body"], msg["ts"])
                if fields: candidates.append((parent["ts"], msg, fields))

    for thread_ts, msg, fields in candidates:
        key = f"message:{fields['messageId']}" if fields.get("messageId") else f"slack:{msg['ts']}"
        task_key = f"task:{fields['taskId']}" if fields.get("taskId") else None
        if key in processed or (task_key and task_key in processed) or key in pending: continue
        summary["new"] += 1
        if dry_run:
            summary.setdefault("would_handle", []).append(
                {"key": key, "taskId": fields.get("taskId"), "objective": fields["objective"][:200]})
            continue
        try:
            resp = invoke_a2a(fields, msg["ts"], msg["author_id"])
            a2a_state, result = extract_result(resp)
            message = result_message(fields, msg["author_id"], a2a_state, result)
            status = result.get("status") or a2a_state
            pending[key] = {"thread_ts": thread_ts, "message": message, "status": status,
                            "taskId": fields.get("taskId"), "objective": fields["objective"]}
            save_state(state)  # claim before posting; retry posts without re-invoking
            post_thread(thread_ts, message)
            processed[key] = {"status": status, "posted": True, "taskId": fields.get("taskId")}
            if task_key: processed[task_key] = processed[key]
            del pending[key]
            summary["handled"] += 1
            if result.get("needs_agent") or result.get("auth_required"):
                summary["needs_agent"].append({"key": key, "taskId": fields.get("taskId"),
                                               "objective": fields["objective"][:500],
                                               "thread_ts": thread_ts, "status": status})
        except Exception as exc:
            summary["errors"].append(f"{key}: {exc}")
            # If A2A succeeded but posting failed, pending_posts retains the reply.
    if not dry_run: save_state(state)
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    try:
        print(json.dumps(poll(dry_run=args.dry_run)))
    except Exception as exc:
        print(json.dumps({"new": 0, "handled": 0, "needs_agent": [], "errors": [str(exc)]}))
        sys.exit(1)
