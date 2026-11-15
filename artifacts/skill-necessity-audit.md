# Skill necessity audit

## Method
For each skill, the author checked four questions:

1. Does it have a unique job that no other skill performs?
2. Does a stage, playbook, router, or coordinator call it?
3. Does removing it lose safety, evidence, or a required user decision?
4. Does it pass `scripts/ste-lint.py` with zero violations?

## Removed and merged (9 skills removed across two passes)

| Removed skill | Reason | Merged into |
|---|---|---|
| `factory-autonomous` | Duplicated `AGENTS.md` continuity rules. | `factory-route` |
| `factory-preferences` | Overlapped `factory-taste` on scope and privacy. | `factory-taste` |
| `factory-eval` | Only referenced once; belongs with skill learning. | `factory-learn` |
| `factory-project-start` | Duplicated `factory-entry` startup and continuity setup. | `factory-entry` |
| `factory-recover` | Only five bullets invoked from routing on stage failure. | `factory-route` |
| `factory-visual-review` | UI verification belongs in the `verify` stage, matching `factory.py`. | `factory-verify` |
| `audit-visual` | Duplicated `audit-verify` for browser and accessibility checks. | `audit-verify` |
| `factory-security` | Had no stage or audit of its own; security checks belong in `verify` and `release`. | `factory-verify`, `factory-release` |
| `audit-taste` | `taste` is cross-cutting memory, not a delivery stage. | `factory-taste` |

## Kept (23 skills total: 22 factory/gate skills + `asd-ste100`)

- **Entry and routing (2):** `factory-entry`, `factory-route` (with `references/bug.md`, `feature.md`, `refactor.md`).
- **Eight stages and eight stage audits (16):** `factory-{idea,spec,design,architecture,plan,build,verify,release}` and `audit-{idea,spec,design,architecture,plan,build,verify,release}`.
- **Pre-release gates (2):** `factory-state-gate`, `untangle`.
- **Memory and improvement (2):** `factory-taste`, `factory-learn`.
- **Writing standard (1):** `asd-ste100`.

## Verification
- Word count across all non-third-party skills and playbooks dropped from ~5,300 words to 2,927 words.
- `python3 .agents/skills/asd-ste100/scripts/ste-lint.py` passes with **0 violations (0 hard, 0 advisory)**.
