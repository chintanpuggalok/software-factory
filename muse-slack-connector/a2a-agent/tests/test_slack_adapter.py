#!/usr/bin/env python3
import sys, uuid
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
import slack_adapter as sa

body = """<@<CHATGPT_DOTS_BOT_USER_ID>> please
```text
A2A HANDOFF
agent: urn:dot:<owner>:chatgpt-dots
target: urn:muse:chintan:primary
messageId: test-msg-1
taskId: test-task-1
contextId: test-ctx-1
objective: Compute 17 × 19.
constraints: No external actions.
deliverables: Numeric answer.
```"""
fields = sa.parse_handoff(body)
assert fields and fields["objective"] == "Compute 17 × 19.", fields
assert sa.parse_handoff("A2A HANDOFF\nagent: urn:muse:chintan:primary\nobjective: <what needs doing>") is None
assert sa.parse_handoff("A2A HANDOFF\ntarget: someone-else\nobjective: Compute 1+1") is None

# Live local A2A gateway: deterministic arithmetic + needs-agent routing.
for objective, expect_state, expect_value in [
    ("Compute 17 × 19.", "TASK_STATE_COMPLETED", 323),
    ("Research competitors and recommend a strategy.", "TASK_STATE_INPUT_REQUIRED", None),
]:
    f = {"agent": "urn:dot:<owner>:chatgpt-dots", "target": sa.PRIMARY,
         "messageId": f"adapter-test-{uuid.uuid4()}", "taskId": f"adapter-task-{uuid.uuid4()}",
         "contextId": "adapter-test", "objective": objective, "skill": "task-handoff"}
    state, result = sa.extract_result(sa.invoke_a2a(f, "1798400000.000001", "<CHATGPT_DOTS_BOT_USER_ID>"))
    assert state == expect_state, (objective, state, result)
    if expect_value is not None: assert result.get("result") == expect_value, result
    else: assert result.get("needs_agent") is True, result
print("slack adapter tests: PASS")
