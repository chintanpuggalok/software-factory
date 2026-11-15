---
name: factory-release
description: Prepare and check a release. Use when implementation and checks are ready for a production decision.
---

# Prepare the release

1. Summarize the change, test results, UI review, security evidence, known risks, and rollback path. Mark missing evidence.
2. Run pre-release gates or record a justified skip for each:
   - Security and privacy risks across trust boundaries and Cloudflare bindings.
   - `factory-state-gate` for state logic changes.
   - `untangle` when release scope sprawls or a decision blocks release.
3. Run `audit-release` before deployment. Record pending approvals and resolve blocking findings.
4. Request user authorization before merge, new spend, resource provisioning, or production deployment.
5. After authorization, deploy (using `cf` CLI or `wrangler` per project config). Check production health: deployed revision, availability or correctness check, and Workers observability error or log evidence over a stated window.
6. Execute the rollback or prove it outside production. Report any evidence gap. Run `audit-release` again after deployment.

Do not claim deployment or production health without evidence. Do not bypass a failed gate.
