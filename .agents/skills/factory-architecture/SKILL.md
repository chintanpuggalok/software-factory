---
name: factory-architecture
description: Define technical architecture, Cloudflare service bindings, and scale targets. Use after product scope is clear.
---

# Define the architecture

1. Read the scope, `taste/index.md`, and affected systems. Record existing contracts and constraints.
2. List expected users, peak concurrency, traffic, data volume, growth, availability, and budget. Mark unknown values. Do not invent targets.
3. Default to Cloudflare hosting unless the project specifies another platform. Load the `cloudflare` skill to select the simplest fit across Workers, static assets, D1, R2, KV, Queues, and Durable Objects, then load the matching service skill (`workers-best-practices`, `durable-objects`, `agents-sdk`, `frameworks-on-cloudflare`).
4. Apply high-level principles: deep modules with narrow typed interfaces, explicit state machines, boundary input parsing, idempotent writes, and zero speculative abstraction.
5. Include an ASCII data and state flow diagram plus a shadow-path matrix for `empty`, `invalid`, `timeout`, `conflict`, and `partial failure`.
6. Compare at least two distinct designs for non-trivial choices. Record the chosen design, trade-offs, change triggers, and required user decisions.

Do not provision paid services or spend money without authorization. Send the output to `audit-architecture`. Advance only after `PASS: evidence`.
