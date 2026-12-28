#!/usr/bin/env python3
"""A2A client CLI (official SDK, HTTP+JSON/REST)."""
import argparse, asyncio, json, os, sys, uuid
import httpx
from google.protobuf.json_format import MessageToDict, ParseDict
from a2a.client.card_resolver import A2ACardResolver
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.types.a2a_pb2 import (CancelTaskRequest, GetTaskRequest, ListTasksRequest, Message, Part,
                               ROLE_USER, SendMessageConfiguration, SendMessageRequest)
from a2a.utils.constants import TransportProtocol

BASE = os.getenv("A2A_BASE_URL", "http://127.0.0.1:8765").rstrip("/")
TOKEN = os.getenv("A2A_BEARER_TOKEN", "")
AGENT_ID = os.getenv("A2A_CLIENT_AGENT_ID", "local-test-agent")
HEADERS = {"A2A-Version": "1.0", "X-Agent-ID": AGENT_ID, **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})}

async def make_client(http):
    card = await A2ACardResolver(http, BASE).get_agent_card()
    factory = ClientFactory(ClientConfig(streaming=True, httpx_client=http,
        supported_protocol_bindings=[TransportProtocol.HTTP_JSON],
        accepted_output_modes=["application/json", "text/plain"]))
    return card, factory.create(card)

async def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("card"); sub.add_parser("agents")
    p = sub.add_parser("register"); p.add_argument("card_url")
    p = sub.add_parser("send"); p.add_argument("objective"); p.add_argument("--skill", default="task-handoff")
    p.add_argument("--task-id"); p.add_argument("--context-id"); p.add_argument("--message-id")
    p.add_argument("--delegate-to"); p.add_argument("--stream", action="store_true")
    p = sub.add_parser("get"); p.add_argument("task_id")
    p = sub.add_parser("cancel"); p.add_argument("task_id")
    sub.add_parser("list")
    a = ap.parse_args()
    async with httpx.AsyncClient(headers=HEADERS, timeout=60) as http:
        if a.cmd == "agents":
            print(json.dumps((await http.get(f"{BASE}/registry/agents")).json(), indent=2)); return
        if a.cmd == "register":
            r = await http.post(f"{BASE}/registry/agents", json={"card_url": a.card_url}); print(r.text); return
        card, client = await make_client(http)
        if a.cmd == "card": print(json.dumps(MessageToDict(card), indent=2))
        elif a.cmd == "send":
            data = {"objective": a.objective, "skill": a.skill, "constraints": [], "expected_deliverables": ["structured result"]}
            if a.delegate_to: data["delegate_to"] = a.delegate_to
            req = SendMessageRequest(message=Message(message_id=a.message_id or str(uuid.uuid4()),
                task_id=a.task_id or "", context_id=a.context_id or str(uuid.uuid4()), role=ROLE_USER,
                parts=[Part(text=a.objective), ParseDict({"data": data, "mediaType": "application/json"}, Part())]),
                configuration=SendMessageConfiguration(accepted_output_modes=["application/json", "text/plain"], return_immediately=False))
            req.message.metadata.update({"originating_agent": AGENT_ID, "skill": a.skill, "delegation_depth": 0})
            async for event in client.send_message(req): print(json.dumps(MessageToDict(event), indent=2))
        elif a.cmd == "get": print(json.dumps(MessageToDict(await client.get_task(GetTaskRequest(id=a.task_id, history_length=20))), indent=2))
        elif a.cmd == "cancel": print(json.dumps(MessageToDict(await client.cancel_task(CancelTaskRequest(id=a.task_id))), indent=2))
        elif a.cmd == "list": print(json.dumps(MessageToDict(await client.list_tasks(ListTasksRequest(page_size=20, history_length=5))), indent=2))
        await client.close()

if __name__ == "__main__": asyncio.run(main())
