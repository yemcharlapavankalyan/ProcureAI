# Architecture

## Phase 2 implementation

Under backend/procureai, main.py composes the app, CORS, errors and lifespan. routes.py owns HTTP handlers and response schemas. config.py validates server settings, database.py owns sessions and metadata, observability.py emits structured events and sarvam.py isolates the provider contract. smoke.py is a private CLI. Tests and migrations live beside this package.

Use synchronous database calls in synchronous request handlers. Keep blocking provider calls out of async handlers. Introduce domain models, business services, repositories and authorization modules with their first real use cases. No empty layers or purchase tools exist.

## Target architecture

One backend application owns business rules and database writes. A web client handles review and capture. A shared database makes atomic decisions and order creation practical. Modules need explicit ownership to keep shared storage from turning into unrestricted cross-module writes.

## Request flow

```text
Owner → Web UI → HTTP boundary → Application services → PostgreSQL
                                     │
                                     ├─ Capture → Provider adapters → Drafts
                                     ├─ Planning → Solver → Independent validator
                                     └─ Review → Approval → Order transaction
```

| Module | Owns | Boundary |
| --- | --- | --- |
| Identity | Business membership and permissions | Resolves caller and business from trusted context |
| Catalog and imports | SKU units, stock snapshots, sales history | Publishes validated, versioned inputs |
| Suppliers | Quotes, evidence and confirmed terms | Exposes comparable offers and expiry |
| AI adapters | Transcription, extraction, language rendering | Returns drafts or errors with provenance |
| Planning | Demand policy, allocation and validation | Consumes snapshots and returns immutable proposals |
| Review and orders | Decisions, state transitions and orders | Accepts authenticated commands only |
| History | Audit events and authorized read views | Records transitions in the same transaction |

## Consistency and failure handling

Compute against captured input versions outside long database transactions. Before publishing a plan, compare current revisions and store the input references, rules, solver status and validated totals together. If inputs changed, request recomputation. Repeat freshness checks at approval and execution under the [database protocol](DATABASE.md).

Keep remote calls outside write transactions. Use bounded timeouts, retry only safe operations and expose a manual path for unavailable AI features. Start synchronously for small inputs. Measure file sizes and solve times before adding a worker or durable queue.

Use request IDs, operation names, durations and stable error codes in logs. Keep operational diagnostics separate from the business audit trail. Track validation failures, provider failures and execution conflicts without logging payloads.

## Scaling decision

A single release couples module deployments and shares process capacity. Revisit isolation when measurements show parsing or optimization interferes with interactive requests. No independent services or orchestration framework are required for the first slice.

## MVP refinements

After validated imports, compute suggestions in-process. Matching resolves SKUs and exact conversions before pricing. Simulation runs the same planner on frozen inputs with overrides and cannot invoke execution. Distinguish business exceptions requiring correction from retryable infrastructure failures. Separate redacted operational traces from durable audit history.

## Phase 3 implementation

The FastAPI application composes access, inventory, supply and document routers around one database. The access dependency authenticates a hashed credential, derives the organization and opens a function-scoped transaction. Context.query and Context.get centralize scoped reads. Composite constraints defend against mixed-organization references.

Inventory keeps movements with the updated balance. Sales aggregates drive a deterministic shortage function. Matching maps pack units and normalized aliases without provider calls. Recommendations are current read-time projections, with no notification scheduler. Comparisons sort exact price ratios and display rounded unit prices separately.

The document storage adapter keeps small PDFs in PostgreSQL. Only explicit owner actions may contact Sarvam. A short transaction claims work before network I/O and a separate transaction saves the result. Review writes the corrected quotation, link and audit record together. This avoids an external queue for the MVP.
