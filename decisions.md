# Decisions

## Confirmed
- Build an autonomous software factory with engineering rigor and context-specific design taste.
- Use a local Pi-based coordinator with project-local state. The user approved this architecture.
- Use the existing subscription. The user explicitly accepts overage charges. No $1 hard cap is required. Do not add paid services without authorization. The adapter does not enforce a dollar limit.
- Run end to end without routine approval within authorized scope. Stop for genuine blockers.
- Use subagents only when explicitly authorized and beneficial.
- Use MIT for original project material. The bundled STE skill retains its own license.
- Use ASD-STE100 for factory instructions and artifacts. Formal compliance remains unverified.
- Use stage-specific audits. Keep skills project-local until finalized. Define architecture and scale targets for product work.
- Use the local `danyuchn/asd-ste100-skill`.
- Keep user-wide preferences outside the repository. Keep project decisions local.
- Use Chromium and Bubblewrap as optional dependencies for isolated browser verification. Do not install them without authorization.
- Use one audit verdict contract: `PASS: evidence`, `REVISE: findings`, `BLOCKED: reason`. Advance only on PASS.
- Route execution through a runtime adapter. Pi and OpenCode are supported; Codex and Claude stay declared until implemented and tested.
- Use `factory-state-gate` before release for state logic changes. It lists implicit state machines and selects the smallest UX, DX, and AX gain without behavior change. A justified skip is allowed.
- Use `untangle` when stuck or as a production gate before release when scope sprawls or a decision blocks release. It records the dump, single blocking constraint, confidence interval, one next action, and parking lot, then sends the record to `audit-release`.
- Keep the skill set aligned to the eight delivery stages plus `factory-entry`, `factory-route`, `factory-state-gate`, `untangle`, `factory-taste`, `factory-learn`, and `asd-ste100`. Enforce zero `ste-lint.py` violations across all factory skills and playbooks.

## Proposals, not approved
- Use independent acceptance scenarios and browser-based design review.
- Use bounded lower-cost agents where cost and permissions justify them.

- Host product projects on Cloudflare by default (Workers, static assets, D1, R2, KV, Queues, Durable Objects, Workflows). Use the `cf` CLI unless the project contains a Wrangler configuration file. Route service work through the installed Cloudflare skills (`cloudflare`, `workers-best-practices`, `cloudflare-app-bootstrap`, `workers-development`, `durable-objects`, `agents-sdk`, `frameworks-on-cloudflare`).
- Enforce explicit high-level (deep modules, explicit state machines, boundary parsing, shadow-path matrix, zero speculative abstraction) and low-level (pure core / imperative shell, flat control flow, strict boundary types, structured errors) engineering principles in `taste/index.md`, `factory-architecture`, `factory-build`, and `audit-build`.

## Open
- How to meter and report model usage for autonomous runs.
- Which first Cloudflare product to use for a live production walkthrough.
