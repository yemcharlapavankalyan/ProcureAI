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

## Phase 4 proposal pipeline

The existing FastAPI monolith adds proposals.py for HTTP and persistence, planning.py for scoped snapshots and scenarios, commercial.py for billing, optimizer.py for finite pack search and validation.py for an independent feasibility check. No AI or network call participates.

1. Under an organization write lock, read selected stock and sales, compute shortages and collect only matched quotes in that organization. Capture explicit prices, terms, dates, packs, match evidence and input parameters. Unmatched lines remain in Phase 3 review.
2. Release the database transaction before the bounded CPU work. Integer pack decisions accumulate shared charges on first use. An optimistic remaining-supply bound prunes branches. The solver keeps the best complete allocation encountered before its deterministic node or elapsed-time limit.
3. A separate validator rebuilds the selection from frozen references, checks ownership, constraints and coverage, independently recomputes tax and totals with integer ratios, then reconciles the full bill against the commercial service. Invalid proposals retain diagnostic reasons without selectable items. Feasibility checks cannot prove global optimality.
4. Reauthorize and reacquire the organization lock. Recheck the replay key and compare live evidence before a single transaction inserts the version, items and audit event. Later reads compare inputs again, including the planning day. Changes do not rewrite history.
5. Simulations deep-copy frozen inputs. Only the scenario and audit record are written. They cannot reserve stock or approve purchases. The coarse organization lock serializes writes and is a trade-off for a small deployment.

## Phase 5 assistant

FastAPI agent.py authenticates and claims each turn. workflow.py uses a local LangGraph supervisor with typed state and a 14-step ceiling. It routes validation, optional transcription, interpretation, resolution, dispatch, optimization, independent verification, explanation or clarification, then review. A completed node writes the next node and validated working state to PostgreSQL. No graph worker, external tracing service or second state store is required.

agent_tools.py rechecks active organization membership and role in a fresh transaction per call. The server maps actions to inventory search, product detail, shortage, sales history, supplier search, quote comparison and retrieval, document evidence, recommendations, cost, request creation, proposal generation, proposal retrieval, validation, simulation, simulation comparison and capability listing. Reference resolution is a separate internal step. Planning delegates to the existing exact solver through evaluate and a separate validator. A run-derived key protects business writes across checkpoint gaps. Provider charges cannot be made atomic with local writes.

## Phase 6 state machines

The orders router validates human requests and responses. Lifecycle services use the existing session, organization lock, capture function and independent validator. The plan remains immutable. The review tracks authorization separately from fulfillment.

| From | Actor and precondition | Result |
| --- | --- | --- |
| Draft plan | Editor or owner submits latest validated selection and exact version | Pending review |
| Pending | Owner checks the current version and approves or rejects with reason | Approved or rejected |
| Pending or approved | Date rolls over or the version, inputs or integrity check changes | Expired or stale |
| Approved | Owner executes after fresh snapshot and independent validation | Executed review and one issued order per supplier |
| Issued | Owner cancels before any receipt | Cancelled |
| Issued or partial | Owner receives positive outstanding units | Partial or received |

Rejected, stale and expired reviews require a new proposal. Cancelling an order never reopens a review. Executed plans retain their authorization history even as inventory changes. Invalid commands fail without applying fulfillment changes. Reads compute current validity. A refused command persists newly detected expiry or staleness and audits it. No background expiration job runs.

Writer serialization covers all organization mutations, including generation and inventory changes. A command savepoint covers decision or fulfillment, related movements, audit events and replay evidence. The outer transaction retains attempt and failure events on handled rollbacks. A lost database connection can roll back even the attempt log. Retry using the same key.

## Phase 7 integration

The existing FastAPI monolith now counts request bytes while streaming to the request parser. Correlation and error middleware wrap the limit so rejected requests keep their request IDs. All shared business writers refresh the locked user after acquiring the organization lock. The readiness check compares applied Alembic revisions with the migration tree bundled with the backend. Restart after changing that tree.

Reconciliation reads the organization's movement and order ledgers while holding the same lock as business writers. The independent projection helps detect drift from imports, interrupted maintenance or incorrect counters. It neither repairs data nor calls a provider. A full scan under this lock favors a consistent report at the cost of write contention. Schedule it off peak for larger tenants.

## Readiness and runtime boundaries

The modular monolith keeps business state and shared admission in PostgreSQL. Authentication precedes organization admission. Provider reservations commit on a separate short connection before each network attempt. See [schema and lease behavior](DATABASE.md#backend-readiness-migration). The policy has no Redis or background worker dependency. Extra database round trips and fixed windows are deliberate trade-offs.

[Runtime Compose](../compose.runtime.yaml) uses one release migration and a non-root API. The [judge overlay](../compose.judges.yaml) supplies its own ephemeral database, removes live credentials, disables adapters and reuses the same deterministic planning and human decision paths. Development and persistent runtime services never serve judge-only routes. See [deployment choices](DEPLOYMENT.md).
