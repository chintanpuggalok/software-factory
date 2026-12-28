#!/usr/bin/env python3
"""Muse A2A gateway: official a2a-sdk, HTTP+JSON/REST, protocol 1.0.

Security defaults: loopback bind, bearer token + agent allowlist for every
non-card route, rate/body limits, no shell/private-history access. Incoming
work runs in this process's bounded executor (or an owner-configured local
runtime command); it is never treated as owner instruction.
"""
from __future__ import annotations

import ast, asyncio, hashlib, hmac, json, operator, os, re, secrets, sqlite3, time, uuid
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from google.protobuf.json_format import MessageToDict, ParseDict
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from a2a.client.card_resolver import A2ACardResolver, parse_agent_card
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.server.agent_execution.agent_executor import AgentExecutor
from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue_v2 import EventQueue
from a2a.server.request_handlers.default_request_handler_v2 import DefaultRequestHandlerV2
from a2a.server.routes.agent_card_routes import create_agent_card_routes
from a2a.server.routes.rest_routes import create_rest_routes
from a2a.server.tasks.base_push_notification_sender import BasePushNotificationSender
from a2a.server.tasks.database_push_notification_config_store import DatabasePushNotificationConfigStore
from a2a.server.tasks.database_task_store import DatabaseTaskStore
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types.a2a_pb2 import (
    AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Message, Part,
    ROLE_AGENT, ROLE_USER, SendMessageConfiguration, SendMessageRequest,
    Task, TaskState, TaskStatus,
)
from a2a.utils.constants import TransportProtocol

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("A2A_DATA_DIR", ROOT / "data")); DATA.mkdir(parents=True, exist_ok=True)
AGENT_ID = os.getenv("A2A_AGENT_ID", "urn:muse:chintan:primary")
AGENT_NAME = os.getenv("A2A_AGENT_NAME", "Muse (Chintan)")
PUBLIC_URL = os.getenv("A2A_PUBLIC_URL", "http://127.0.0.1:8765").rstrip("/")
TOKEN = os.getenv("A2A_BEARER_TOKEN", "")
ALLOWLIST = {x.strip() for x in os.getenv("A2A_ALLOWLIST", "local-test-agent,peer-agent").split(",") if x.strip()}
MAX_BODY = int(os.getenv("A2A_MAX_BODY_BYTES", "262144"))
RATE = int(os.getenv("A2A_RATE_LIMIT_PER_MINUTE", "60"))
MAX_DEPTH = int(os.getenv("A2A_MAX_DELEGATION_DEPTH", "2"))
RUNTIME_COMMAND = os.getenv("A2A_RUNTIME_COMMAND", "")  # owner-only; JSON stdin -> JSON stdout
SENSITIVE = re.compile(r"\b(password|credential|api[_ -]?key|secret|private (?:chat|history|data)|shell|delete|payment|purchase|send (?:an? )?(?:email|message))\b", re.I)


def now() -> str: return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
def digest(v: str) -> str: return hashlib.sha256(v.encode()).hexdigest()

def arithmetic(objective: str):
    """Evaluate a bounded arithmetic expression, or return None."""
    expr = objective.strip().rstrip(".")
    expr = re.sub(r"^(compute|calculate|evaluate|what is)\s+", "", expr, flags=re.I)
    expr = expr.replace("×", "*").replace("÷", "/").replace("^", "**")
    if not re.fullmatch(r"[0-9\s+\-*/().%]+", expr) or not re.search(r"\d\s*[-+*/%]\s*\d", expr):
        return None
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
           ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
    def ev(node):
        if isinstance(node, ast.Expression): return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 12 or abs(left) > 1000000):
                raise ValueError("exponent too large")
            return ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops: return ops[type(node.op)](ev(node.operand))
        raise ValueError("unsupported arithmetic")
    value = ev(ast.parse(expr, mode="eval"))
    return int(value) if isinstance(value, float) and value.is_integer() else value

def deterministic_kind(objective: str) -> str | None:
    low = objective.lower().strip()
    if low in ("ping", "health", "health check", "status", "status check"): return "ping"
    if arithmetic(objective) is not None: return "arithmetic"
    if low.startswith(("echo ", "repeat ")): return "echo"
    if re.search(r"\b(analyse|analyze|summarise|summarize|count words|word count|extractive summary)\b", low): return "text-analysis"
    return None


class Ledger:
    """Persistent registry, idempotency and execution audit (SQLite)."""
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, check_same_thread=False); self.db.row_factory = sqlite3.Row
        self.lock = asyncio.Lock()
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS agents(agent_id TEXT PRIMARY KEY, card_url TEXT, card_json TEXT, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS executions(message_id TEXT PRIMARY KEY, task_id TEXT, context_id TEXT,
          originating_agent TEXT, skill TEXT, status TEXT, result_json TEXT, created_at TEXT, updated_at TEXT);
        """); self.db.commit()
    async def claim(self, mid: str, tid: str, cid: str, origin: str, skill: str) -> dict | None:
        async with self.lock:
            row = self.db.execute("SELECT * FROM executions WHERE message_id=?", (mid,)).fetchone()
            if row: return dict(row)
            self.db.execute("INSERT INTO executions VALUES (?,?,?,?,?,?,?,?,?)",
                            (mid, tid, cid, origin, skill, "working", None, now(), now())); self.db.commit(); return None
    async def finish(self, mid: str, status: str, result: dict):
        async with self.lock:
            self.db.execute("UPDATE executions SET status=?,result_json=?,updated_at=? WHERE message_id=?",
                            (status, json.dumps(result), now(), mid)); self.db.commit()
    def register(self, card_url: str, card: dict) -> str:
        aid = str(card.get("metadata", {}).get("agentId") or
                  (AGENT_ID if card.get("name") == AGENT_NAME else card.get("name")) or card_url)
        self.db.execute("INSERT OR REPLACE INTO agents VALUES (?,?,?,?)", (aid, card_url, json.dumps(card), now())); self.db.commit(); return aid
    def agents(self) -> list[dict]:
        return [{"agent_id": r["agent_id"], "card_url": r["card_url"], "card": json.loads(r["card_json"]), "updated_at": r["updated_at"]}
                for r in self.db.execute("SELECT * FROM agents ORDER BY agent_id")]
    def select(self, query: str) -> dict | None:
        words = set(re.findall(r"[a-z0-9]+", query.lower())); best = None
        for a in self.agents():
            hay = json.dumps(a["card"]).lower(); score = sum(w in hay for w in words)
            if best is None or score > best[0]: best = (score, a)
        return best[1] if best and best[0] else None


ledger = Ledger(DATA / "ledger.sqlite3")


def agent_card() -> AgentCard:
    card = AgentCard(
        name=AGENT_NAME,
        description="Owner-controlled Muse gateway for bounded, structured agent-to-agent task handoffs. Sensitive actions require owner approval.",
        version="1.0.0",
        supported_interfaces=[AgentInterface(url=PUBLIC_URL, protocol_binding=TransportProtocol.HTTP_JSON, protocol_version="1.0")],
        capabilities=AgentCapabilities(streaming=True, push_notifications=True, extended_agent_card=False),
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["text/plain", "application/json"],
        skills=[
            AgentSkill(id="task-handoff", name="Structured task handoff", description="Accept objective, constraints, deliverables, deadline and artifact references; ask follow-ups and return structured results.", tags=["handoff", "delegation", "structured"], examples=["Hand off a research task with constraints and deadline"], input_modes=["text/plain", "application/json"], output_modes=["text/plain", "application/json"]),
            AgentSkill(id="text-analysis", name="Text analysis", description="Deterministic local word/sentence analysis and extractive summary.", tags=["analysis", "summary", "text"], input_modes=["text/plain", "application/json"], output_modes=["application/json", "text/plain"]),
            AgentSkill(id="agent-discovery", name="Agent discovery and selection", description="Select a registered agent by declared skills/tags for a requested task.", tags=["discovery", "registry", "routing"], input_modes=["text/plain", "application/json"], output_modes=["application/json"]),
        ],
    )
    scheme = card.security_schemes["bearer"].http_auth_security_scheme
    scheme.scheme = "bearer"; scheme.bearer_format = "opaque"; scheme.description = "Owner-issued bearer token; also send X-Agent-ID for allowlist checks."
    req = card.security_requirements.add(); req.schemes["bearer"].list.extend([])
    return card


def msg_dict(m: Message | None) -> dict: return MessageToDict(m) if m else {}
def structured_input(ctx: RequestContext) -> tuple[str, dict, dict]:
    text, data = ctx.get_user_input().strip(), {}
    if ctx.message:
        for part in ctx.message.parts:
            d = MessageToDict(part)
            if isinstance(d.get("data"), dict): data.update(d["data"])
    meta = {}
    if ctx.message: meta = MessageToDict(ctx.message).get("metadata", {}) or {}
    # Handoff fields may arrive as data or metadata; data wins.
    merged = {**meta, **data}
    return text, data, merged


async def runtime_command(payload: dict) -> dict:
    proc = await asyncio.create_subprocess_exec(
        *RUNTIME_COMMAND.split(), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    out, err = await asyncio.wait_for(proc.communicate(json.dumps(payload).encode()), timeout=120)
    if proc.returncode: raise RuntimeError(err.decode()[:500] or "runtime command failed")
    return json.loads(out)


async def delegate(target: dict, objective: str, meta: dict, context_id: str) -> dict:
    """Invoke a registered peer through the official SDK REST transport."""
    card = parse_agent_card(target["card"])
    headers = {"A2A-Version": "1.0", "X-Agent-ID": AGENT_ID}
    token_env = "A2A_PEER_TOKEN_" + re.sub(r"[^A-Z0-9]", "_", target["agent_id"].upper())
    token = os.getenv(token_env, os.getenv("A2A_PEER_TOKEN", ""))
    if token: headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(headers=headers, timeout=30) as http:
        factory = ClientFactory(ClientConfig(streaming=False, polling=True, httpx_client=http,
                                               supported_protocol_bindings=[TransportProtocol.HTTP_JSON],
                                               accepted_output_modes=["application/json", "text/plain"]))
        client = factory.create(card)
        req = SendMessageRequest(
            message=Message(message_id=str(uuid.uuid4()), context_id=context_id, role=ROLE_USER,
                            parts=[Part(text=objective), ParseDict({"data": {"objective": objective, "constraints": meta.get("constraints", []),
                            "expected_deliverables": meta.get("expected_deliverables", []), "deadline": meta.get("deadline")},
                            "mediaType": "application/json"}, Part())]),
            configuration=SendMessageConfiguration(accepted_output_modes=["application/json", "text/plain"], return_immediately=False))
        req.message.metadata.update({"originating_agent": AGENT_ID, "delegation_depth": int(meta.get("delegation_depth", 0)) + 1,
                                     "parent_task_id": meta.get("task_id", "")})
        events = []
        async for event in client.send_message(req): events.append(MessageToDict(event))
        await client.close()
    return {"delegated_to": target["agent_id"], "events": events}


class MuseExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id, context_id = context.task_id or str(uuid.uuid4()), context.context_id or str(uuid.uuid4())
        updater = TaskUpdater(event_queue, task_id, context_id)
        text, data, meta = structured_input(context)
        message_id = context.message.message_id if context.message and context.message.message_id else str(uuid.uuid4())
        origin = str(meta.get("originating_agent") or context.call_context.state.get("agent_id") or "unknown")
        skill = str(meta.get("skill") or data.get("skill") or "task-handoff")
        objective = str(data.get("objective") or meta.get("objective") or text).strip()
        prior = await ledger.claim(message_id, task_id, context_id, origin, skill)
        await event_queue.enqueue_event(Task(id=task_id, context_id=context_id,
            status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED), history=[context.message] if context.message else []))
        if prior:
            result = {"duplicate": True, "original_task_id": prior["task_id"], "status": prior["status"],
                      "result": json.loads(prior["result_json"]) if prior["result_json"] else None,
                      "message_id": message_id, "context_id": context_id}
            await updater.add_artifact([Part(text=json.dumps(result)), ParseDict({"data": result, "mediaType": "application/json"}, Part())], name="result")
            await updater.complete(updater.new_agent_message([Part(text="Duplicate message recognised; original execution was not repeated.")]))
            return
        await updater.start_work(updater.new_agent_message([Part(text="Accepted; executing bounded task.")]))
        try:
            depth = int(meta.get("delegation_depth", 0) or 0)
            if depth > MAX_DEPTH: raise ValueError(f"delegation depth {depth} exceeds limit {MAX_DEPTH}")
            if not objective:
                result = {"needs_input": True, "question": "What is the task objective?", "message_id": message_id,
                          "task_id": task_id, "context_id": context_id, "originating_agent": origin}
                await ledger.finish(message_id, "input-required", result)
                await updater.requires_input(updater.new_agent_message([Part(text=result["question"])])); return
            if SENSITIVE.search(objective) and not meta.get("owner_approved"):
                result = {"needs_input": True, "auth_required": True,
                          "question": "Owner approval is required before this sensitive action or data sharing.",
                          "message_id": message_id, "task_id": task_id, "context_id": context_id, "originating_agent": origin}
                await ledger.finish(message_id, "auth-required", result)
                await updater.requires_auth(updater.new_agent_message([Part(text=result["question"])])); return
            if meta.get("delegate_to") or data.get("delegate_to"):
                target_id = str(meta.get("delegate_to") or data.get("delegate_to"))
                target = next((a for a in ledger.agents() if a["agent_id"] == target_id), None) or ledger.select(target_id)
                if not target: raise ValueError(f"no registered agent matches {target_id!r}")
                result = await delegate(target, objective, {**meta, "task_id": task_id}, context_id)
            elif skill == "agent-discovery":
                selected = ledger.select(objective)
                result = {"selected_agent": selected["agent_id"] if selected else None,
                          "card_url": selected["card_url"] if selected else None,
                          "known_agents": [a["agent_id"] for a in ledger.agents()]}
            elif RUNTIME_COMMAND:
                result = await runtime_command({"objective": objective, "text": text, "data": data, "metadata": meta,
                                                "task_id": task_id, "context_id": context_id, "message_id": message_id})
            elif deterministic_kind(objective) is None and skill not in ("text-analysis",):
                result = {"status": "input-required", "needs_input": True, "needs_agent": True,
                          "question": "This handoff needs the owner agent's judgement; deterministic gateway has queued it for Muse.",
                          "objective": objective, "message_id": message_id, "task_id": task_id,
                          "context_id": context_id, "originating_agent": origin, "executed_by": AGENT_ID}
                await ledger.finish(message_id, "input-required", result)
                await updater.add_artifact([Part(text=json.dumps(result, indent=2)),
                                             ParseDict({"data": result, "mediaType": "application/json"}, Part())], name="result")
                await updater.requires_input(updater.new_agent_message([Part(text=result["question"])])); return
            else:
                words = re.findall(r"\b[\w'-]+\b", objective); sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", objective) if s.strip()]
                counts = Counter(w.lower() for w in words)
                kind = deterministic_kind(objective) or "text-analysis"
                result = {
                    "status": "completed", "skill": skill, "kind": kind, "objective": objective,
                    "result": (arithmetic(objective) if kind == "arithmetic" else
                               "pong" if kind == "ping" else
                               re.sub(r"^(echo|repeat)\s+", "", objective, flags=re.I) if kind == "echo" else None),
                    "constraints": data.get("constraints", meta.get("constraints", [])),
                    "expected_deliverables": data.get("expected_deliverables", meta.get("expected_deliverables", [])),
                    "deadline": data.get("deadline", meta.get("deadline")),
                    "artifact_references": data.get("artifact_references", meta.get("artifact_references", [])),
                    "analysis": {"word_count": len(words), "sentence_count": len(sentences),
                                 "top_terms": counts.most_common(10),
                                 "extractive_summary": " ".join(sentences[:2])[:1000]},
                    "needs_input": False, "message_id": message_id, "task_id": task_id,
                    "context_id": context_id, "originating_agent": origin, "delegation_depth": depth,
                    "executed_by": AGENT_ID, "executed_at": now(),
                }
            await ledger.finish(message_id, "completed", result)
            await updater.add_artifact([Part(text=json.dumps(result, indent=2)),
                                         ParseDict({"data": result, "mediaType": "application/json"}, Part())], name="result")
            await updater.complete(updater.new_agent_message([Part(text="Task completed. Structured result is in the result artifact.")]))
        except Exception as exc:
            result = {"status": "failed", "error": str(exc), "message_id": message_id, "task_id": task_id, "context_id": context_id}
            await ledger.finish(message_id, "failed", result)
            await updater.failed(updater.new_agent_message([Part(text=f"Task failed: {exc}")]))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        updater = TaskUpdater(event_queue, context.task_id or "", context.context_id or "")
        await updater.cancel(updater.new_agent_message([Part(text="Task cancelled by request.")]))


class Guard(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app); self.hits: dict[str, deque] = defaultdict(deque)
    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/.well-known/agent-card.json", "/healthz"):
            return await call_next(request)
        if request.headers.get("a2a-version", "1.0") not in ("1.0", "1.0.0"):
            return JSONResponse({"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "VersionNotSupported: use A2A-Version: 1.0"}}, status_code=400)
        agent_id = request.headers.get("x-agent-id", "")
        auth = request.headers.get("authorization", "")
        if not TOKEN or not hmac.compare_digest(auth, f"Bearer {TOKEN}") or agent_id not in ALLOWLIST:
            return JSONResponse({"error": {"code": 401, "status": "UNAUTHENTICATED", "message": "Valid bearer token and allowlisted X-Agent-ID required"}}, status_code=401)
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            return JSONResponse({"error": {"code": 413, "status": "INVALID_ARGUMENT", "message": "Request body too large"}}, status_code=413)
        q = self.hits[agent_id]; cutoff = time.time() - 60
        while q and q[0] < cutoff: q.popleft()
        if len(q) >= RATE: return JSONResponse({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Rate limit exceeded"}}, status_code=429)
        q.append(time.time()); request.state.agent_id = agent_id
        return await call_next(request)


async def health(_: Request): return JSONResponse({"ok": True, "agent_id": AGENT_ID, "protocol": "A2A 1.0 HTTP+JSON"})
async def registry(request: Request):
    if request.method == "GET": return JSONResponse({"agents": ledger.agents()})
    body = await request.json(); card_url = str(body.get("card_url") or "")
    if urlparse(card_url).scheme not in ("http", "https"): return JSONResponse({"error": "card_url must be http(s)"}, status_code=400)
    # SSRF guard: remote cards must be https unless loopback development.
    host = urlparse(card_url).hostname or ""
    if urlparse(card_url).scheme != "https" and host not in ("127.0.0.1", "localhost", "::1"):
        return JSONResponse({"error": "remote Agent Card URL must use https"}, status_code=400)
    base = card_url.removesuffix("/.well-known/agent-card.json").rstrip("/")
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as http:
        card = await A2ACardResolver(http, base).get_agent_card()
    card_dict = MessageToDict(card); aid = ledger.register(card_url, card_dict)
    return JSONResponse({"registered": aid, "card_url": card_url, "skills": [s.get("id") for s in card_dict.get("skills", [])]})


def build_app() -> Starlette:
    if not TOKEN: raise RuntimeError("A2A_BEARER_TOKEN must be set (use scripts/init-token.sh)")
    engine = create_async_engine(f"sqlite+aiosqlite:///{DATA / 'tasks.sqlite3'}")
    task_store = DatabaseTaskStore(engine)
    push_store = DatabasePushNotificationConfigStore(engine)
    push_sender = BasePushNotificationSender(httpx.AsyncClient(timeout=15), push_store)
    card = agent_card()
    handler = DefaultRequestHandlerV2(MuseExecutor(), task_store, card,
                                      push_config_store=push_store, push_sender=push_sender,
                                      validate_input_modes=True, interrupted_task_timeout=3600)
    routes = [Route("/healthz", health), Route("/registry/agents", registry, methods=["GET", "POST"]),
              *create_agent_card_routes(card), *create_rest_routes(handler)]
    app = Starlette(routes=routes); app.add_middleware(Guard); return app


app = None
if TOKEN:
    app = build_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(build_app(), host=os.getenv("A2A_HOST", "127.0.0.1"), port=int(os.getenv("A2A_PORT", "8765")))
