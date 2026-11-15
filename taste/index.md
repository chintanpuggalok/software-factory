# Taste index

## Confirmed design baseline
- Prefer minimalism and Apple-inspired design, adapted to the product.
- Study up to three market leaders in the relevant segment. Prefer familiar flows when they fit.

## Confirmed technical and platform taste
- **Default platform:** Host projects on Cloudflare (Workers, static assets, D1, R2, KV, Durable Objects, Queues, Workflows) unless the project states otherwise.
- **Cloudflare tooling:** Use the `cf` CLI unless the project contains `wrangler.jsonc`, `wrangler.json`, or `wrangler.toml`. Load the matching Cloudflare skill (`cloudflare`, `cf-cli`, `wrangler`, `workers-best-practices`, `workers-development`, `cloudflare-app-bootstrap`, `durable-objects`, `agents-sdk`, `frameworks-on-cloudflare`) for the active service.
- **High-level engineering principles:**
  - Deep modules with narrow, typed interfaces. No shallow pass-through layers.
  - Explicit state machines and one source of truth. Make invalid states unrepresentable.
  - Parse and validate all untrusted inputs at system boundaries (HTTP, storage, queues, model outputs).
  - Fail-closed defaults, explicit timeouts, idempotent mutations, and shadow-path coverage (`empty`, `invalid`, `timeout`, `conflict`, `partial failure`).
  - Zero speculative abstraction. Build the smallest architecture that meets the scale target.
- **Low-level engineering principles:**
  - Pure core, imperative shell. Keep domain and state logic pure. Isolate I/O and Cloudflare bindings at the edge.
  - Guard clauses and flat control flow. Small, single-purpose functions and files.
  - Strict types at module boundaries and structured error handling. Never swallow errors silently.
  - Test real behavior and boundary contracts, not internal mocks.
