# Proposed data model

Phase 2 provides a synchronous SQLAlchemy engine with psycopg, connection pre-ping, bounded pool waits and a declarative base. Use `with db.sessions.begin() as session` to commit on success and roll back on failure. The app disposes the pool on shutdown. Alembic shares configuration and metadata. See [local commands](../README.md).

## Phase 3 tables

| Migration | Relationships and constraints |
| --- | --- |
| c7f88cb1d034 | organizations own users and audit. Users have organization-unique names and unique token digests. |
| f01b1d07c0ab | products hold SKU, category, aliases, packaging and balances. movements reference product and actor. sales are unique per product and day. |
| 24c3a1cce7b1 | suppliers link to products through supplier_products. quotes are unique by supplier and reference. quote_items hold nullable matches, JSON evidence, NUMERIC prices and rates. |
| 30e4f12197f8 | documents store private bytes, organization-unique digest, job state, extraction and optional confirmed quote link. |

Each owned table indexes org_id. Composite foreign keys keep supplier, product, quote and document links inside an organization. Row locks serialize stock replacement, match confirmation and document transitions. IDs are integers and access is checked separately. Audit entries are application-written, without tamper-proof storage.

## Future procurement schema

Use opaque IDs, UTC timestamps and business-scoped foreign keys. Include business_id in unique keys and references across tenant-owned records to prevent accidental cross-business links.

| Records | Key data and constraints |
| --- | --- |
| businesses, users, memberships | Unique business and user pair, role and active state |
| products, import_batches | Unique SKU per business, base unit, source type, digest, status and revision |
| stock_snapshots, sales_rows | Product, batch, time or period and quantity. Preserve prior snapshots. Deduplicate sales by stable source identity. |
| suppliers, quotes, quote_lines | Supplier, revision, validity, currency, source locator, confirmed charges, product, pack conversion, price, minimum and lead time |
| instructions | Confirmed structured intent, budget, language and revision |
| plans, plan_versions, allocations | Unique plan and version pair, input revisions, policy and solver metadata, totals and supplier line breakdowns |
| decisions | One terminal decision per version, actor, time, result and optional reason |
| purchase_orders, order_lines | Unique business, plan version and supplier tuple. Copy confirmed terms, quantities and amounts for history. |
| idempotency_records | Unique business, caller, operation and key. Store request digest and resulting resource reference. |
| audit_events | Actor, entity version, action, timestamp, request ID and outcome. Restrict updates and deletion. |

Use integer paise for final INR amounts and checked integer bounds. Preserve quoted precision with exact decimal values until the rounding rule is agreed. Reject unsupported precision or units. Require positive order quantities and nonnegative costs. Index business-scoped lookups by SKU, quote validity and plan creation time.

## State and transaction protocol

A validated version starts in `pending_review`. It may become `rejected` or `approved`. Only `approved` can become `executed`. Superseded or stale open versions become `invalidated`. Keep calculation inputs and lines immutable. Replanning creates a new version.

1. Authorize the caller and claim a request key in a transaction. Replay a matching committed result after checking access. Reject reuse with different input.
2. Lock the plan and relevant revision records in a consistent order. Check current version, state, expiry and input revisions. Input writers must coordinate on the same records. A decision writes its actor and event atomically.
3. For execution, verify recorded approval, recompute constraints and totals, insert all orders and lines, update state and append the audit event. Save the replay reference and commit together.
4. Roll back on any failure. A lost response can be retried with the same key. A competing key cannot bypass state and uniqueness constraints.

Phase 6 tracks internally committed quantities separately from imported incoming stock. Agree retention, deletion, migration recovery and idempotency lifetime before production.

## Additional proposed records

Match reviews link source line, candidate SKU, rational conversion and actor. Cost components retain charge basis and rounding adjustments. Scenarios reference baseline version and overrides without approval state. Deduplicate suggestions by business, stock revision and SKU. Exceptions retain entity revision, blocking code, resolution actor and time. AI attempts retain operation, request ID, configuration reference, latency, attempt number, outcome and optional token counts. Exclude raw prompts.

## Phase 4 proposals

Migration e85cd97d4239 adds nullable gst_inclusive, handling and minimum_order columns to quotes, plus an organization-qualified quote item key. Existing quotes are never backfilled with guessed fees.

- procurement_requests stores organization, actor, hashed replay key and original parameters.
- plans stores one insert-only version per generation under its request, including input evidence, solver configuration, result, allocated costs and independent checks.
- plan_items records validated pack quantities and composite references to product, supplier, quote line and plan.
- scenarios references the original plan and stores separate overrides, inputs, results and comparisons. All four tables are organization-scoped. Requests, plans and scenarios have creation timestamps.

The API provides no update or delete path for these records. This is application immutability, not protection against privileged database changes. Downgrade discards Phase 4 records and the three new quote fields. Test it only on disposable databases.

## Phase 5 persistence

Revision e23a0c486acf follows e85cd97d4239. Conversations hold creator, response language, pending intent and active run. Agent runs hold a hashed key, request fingerprint, checkpoint, response evidence, provider metrics, status, retries, error and optional deferred WAV. Conversation messages are unique by organization, run and role. Agent tools record name, status and latency. Composite foreign keys scope links to the organization. Completion replaces the working checkpoint with step names and saves the two messages atomically. Downgrade drops these four tables and their data. Preserve required records before rollback.

## Phase 6 accounting

Migration 3dfd6f754045 follows e23a0c486acf. Reviews bind one organization and plan to its request, version, policy, selected suppliers, quantities, landed paise and SHA-256 digest of the full plan identity, snapshot and result. One decision per review stores the matching digest, outcome, owner, timestamp and note. A PostgreSQL trigger rejects decision updates and deletes. Orders link back through the review. Unique supplier per review and unique order number prevent duplicate issuance. Each order stores its frozen supplier bill and expected date based on longest selected lead time. Order lines reference quote lines and products. Procurement commands store actor-scoped hashed keys, command fingerprints and successful responses. Audit rows add correlation and state changes.

- Available = on hand − reserved. Projected = available + externally reported incoming + outstanding internal commitments. Exclude internal orders from imports. Import reconciliation remains an operator responsibility.
- Issuing increases product committed units and allocated quote packs. Allocation counts both outstanding and delivered packs against that specific quotation. Availability across different quotes is independent.
- Receipt transfers normalized units from committed to on hand. Projected inventory stays constant. Database checks bound received units by ordered units and prevent negative commitments. Physical adjustments still use the existing inventory correction workflow.
- Cancellation before receipt releases the entire outstanding quantity and quote allocation. Outstanding is zero for cancelled lines. Original quantities and bills stay visible.
- Downgrade removes Phase 6 history, commitments and allocation counters. Use only on disposable data or after backup and reconciliation of open orders. Physical receipts already posted are not reversed.

## Phase 7 verification

No migration was needed. Reconcile physical, reserved and external incoming balances against summed movement deltas. Independently derive outstanding product quantities from frozen order lines less receipts, excluding cancellations. Sum packs on all non-cancelled orders, including received orders, for quote allocation. Check order line quantities and final receipt states against the bill. Review discrepancies against the source records before correcting inventory. Consistent ledgers cannot establish warehouse counts or detect an external feed double-counted at source.

The isolated dump and restore test compares ordered public table contents and sequence values before exercising the restored database. Keep the migration directory available to the runtime. An unreachable, uninitialized or out-of-date database fails readiness.

## Backend readiness migration

Revision `c78d8f7fcaf8` follows `3dfd6f754045`. It adds timezone-aware users.expires_at and users.last_seen, and organizations.demo_until for temporary sessions. Existing members start with a seven-day absolute lifetime from migration. Database time initializes activity. Keep application and database clocks synchronized. Downgrade loses these fields and resource accounting.

Shared usage_buckets has a compound primary key of scope, kind and fixed epoch window. Scope is a hashed peer address, an organization or the shared provider budget. Atomic upserts enforce caps. A separate small connection pool prevents a business rollback from erasing reservations. Daily and minute rows become eligible for opportunistic cleanup after 31 days and 120 seconds respectively. Inactive databases need separate retention management.

An organization-scoped transaction advisory lock serializes admission even across minute changes. request_leases counts active protected requests in all workers. Normally released on completion, abandoned leases expire after 900 seconds. Keep ingress request deadlines shorter than that lease. The controls depend on every replica using the same database and policy. No customer content is recorded in these counters.
