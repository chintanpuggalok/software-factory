---
name: factory-plan
description: Plan a bounded product implementation. Use after scope and architecture exist or when a complex change needs a plan.
---

# Plan the work

1. Read the spec, architecture, scale targets, project rules, and design brief. Load only context needed for this plan.
2. Split the work into the smallest useful release and bounded changes. List dependencies and risks.
3. Define tests, independent acceptance scenarios, and release evidence.
4. Mark decisions that need user authorization. Set one spending ceiling per delegated task. Do not cap a delegate's tool calls.
5. Record the plan and next action. Request authorization for paid dependencies, schema or API breaks, excess spend, or workflow changes.

Complete the plan before implementation. Send the output to `audit-plan`. Advance only after `PASS: evidence`. Pass `factory-build` the goal, decisions, artifact paths, open questions, and next action.
