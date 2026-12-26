# HTTP API

Use the [frontend integration guide](FRONTEND_INTEGRATION.md) for the complete current inventory, role matrix, response fields, list behavior and retry rules. The following sections retain examples by milestone.

## Implemented Phase 2 routes

| GET path | Result |
| --- | --- |
| /health/live | 200 with status live, no dependencies |
| /health/ready | 200 with status ready after verifying the applied migration heads, otherwise 503 DATABASE_UNAVAILABLE |
| /api/v1/info | 200 with name ProcureAI and api_version v1 |

Application responses include a server-generated X-Request-ID. HTTP errors use an error object with code, message and request_id. No raw validation values or database details are returned. Development and test expose /docs and /openapi.json. Production disables both. No public AI route exists.

## Implemented Phase 3 API

All paths below use /api/v1 with Authorization Bearer authentication. Every user reads within their own organization. Owners and editors write unless marked owner only. Missing or invalid credentials return 401, forbidden roles 403, foreign or absent IDs 404, duplicates or state conflicts 409 and invalid input 422. Bodies reject unknown fields. Swagger lists the schemas.

| Route | Behavior |
| --- | --- |
| GET /me | Caller, organization and role |
| POST /members · DELETE /members/{id} | Owner issues a one-time editor or viewer credential or revokes membership |
| GET /audit | Owner sees latest 100 actions, target IDs or import counts and actors |
| GET · POST /inventory | List or create. Filter by category or q, paginate by offset and limit (1–100). |
| GET · PUT · DELETE /inventory/{id} | Read, replace full snapshot or archive empty inventory. SKU and unit cannot change. Include reservations and inbound in every PUT. |
| GET /inventory/{id}/movements · /inventory/{id}/sales | Last 100 movement deltas or daily sales (limit up to 365) |
| POST /imports/inventory · /imports/sales | Atomic UTF-8 text/csv body, maximum 1,000 rows and 1 MB. Insert only. |
| GET /shortages | Window 1–365 days and horizon 1–90 days, both default 7. Includes no-gap records. |
| GET · POST /suppliers | List or create by name and city |
| GET · POST /suppliers/{id}/catalog | List or associate supplier code with product_id |
| POST /quotes · GET /quotes/{id} | Enter a reviewed quote or retrieve it with match evidence |
| POST /quote-items/{id}/confirm | Resolve uncertain product_id after checking unit compatibility |
| GET /inventory/{id}/comparison | Matched lines, prices in INR per base unit, supplier conditions and exclusion flags |
| GET /recommendations | Current actions computed on read from stock and quote evidence |
| POST /documents · GET /documents/{id} | Private application/pdf body up to 5 MB. Retrieve status, checksum, draft and evidence. |
| POST /documents/{id}/extract | Owner only. First call submits, subsequent calls poll pending job. Requires DOCUMENT_AI_ENABLED. Never automatically replay submission. |
| POST /documents/{id}/review | Correct and confirm a complete quotation against the source. Accepts uploaded, failed or review state once. |

Use [inventory headers](../backend/tests/fixtures/synthetic/inventory.csv) with aliases separated by pipes. Daily sales require sku,day,quantity with ISO dates and nonnegative integer base units. Invalid batches return error.rows with record numbers starting at 2 and no partial writes.

### Synthetic confirmed quotation

Replace supplier_id with a local supplier. Submit decimal strings for fractional INR and rates. Prices are per quoted pack, rates in percent and freight per quote. Missing conditions stay unknown. The same body applies to document review. Explicitly choose a supplier and correct extracted values. Never submit a model response directly.

```json
{"supplier_id":1,"reference":"SYN-101","issued":"2026-01-01","valid_until":"2027-12-31","freight":"350.00","handling":"0","minimum_order":"0","gst_inclusive":false,"terms":"Net 15","lines":[{"sku":"R25","description":"Sona Masoori Rice","unit":"kg","size":"25","price":"1250.00","available":40,"moq":2,"lead_days":4,"gst":"5","discount":"0"}]}
```

## Implemented Phase 4 routes

All use /api/v1 and an authenticated organization. Editors and owners can calculate and generate. Viewers have read access. For every persisted POST send Idempotency-Key with 8–80 letters, digits, underscores or hyphens. The server hashes keys scoped to actor, organization, operation and parent. Replays return the existing record. Changed payloads with the same key return 409. A new generation key produces a new version. See the separate Phase 6 routes below for approval and fulfillment.

| Method and path | Input or result |
| --- | --- |
| POST /landed-cost | deadline and items of line_id and packs. Checks current offer terms, limits and dates. No replay key needed. |
| POST /procurement-requests | Save budget_paise, deadline and product_ids. Returns request id. |
| POST /procurement-requests/{id}/plans | No body. Capture live data, solve, validate and persist a new version or an explicitly marked diagnostic. |
| GET /plans/{id} | Unique version ID, request, version number, inputs, solver output, validation, selection evidence and current stale flag |
| GET /plans/{id}/validation | Recorded checks, coverage and current stale flag |
| GET /plans/{id}/costs | Historical allocated cost breakdown. Rejected candidates return 409. |
| POST /plans/{id}/simulations | Apply explicit overrides to frozen plan inputs. Stale baselines remain historical experiments. |
| GET /simulations/{id} | Separate scenario record with inputs and result |
| GET /simulations/{id}/comparison | Original and simulated costs, suppliers, remaining budget, coverage, deltas and overrides |

### Synthetic request examples

Use real IDs from the organization and a current or future ISO deadline. Quote fields handling, minimum_order and freight are INR strings. gst_inclusive is a boolean. Missing fields exclude an offer even if Phase 3 base-price comparison is available. The planning API uses integer paise throughout. See [cost policy](COMMERCIAL.md).

```json
{"product_ids":[1,2],"deadline":"2027-01-10","budget_paise":300000,"priorities":{"1":3,"2":2},"window":7,"horizon":7,"excess_pct":100,"require_full":false}
```

Use 1–16 distinct active products and at most 32 matched lines including expired history. Narrow the product list if the snapshot exceeds that limit (413). Window 1–365 days, horizon 1–90 days. Tier 3 is highest. Defaults map critical to 3, high to 2 and other records to 1. Default excess_pct 100 allows up to twice a gap, while 0 forbids surplus. Full mode requires every positive gap covered. Unknown IDs or invalid overrides fail closed.

```json
{"deadline":"2027-01-10","items":[{"line_id":7,"packs":2},{"line_id":8,"packs":3}]}
```

Simulation example. All fields are optional but supply at least one change. requirements replaces net shortages in base units keyed by product ID. prices sets pack prices by line ID. freight and minimums are keyed by quote ID. blocked contains supplier IDs. Overrides must reference the frozen input set.

```json
{"budget_paise":500000,"blocked":[2],"prices":{"7":120000},"priorities":{"1":3},"requirements":{"1":60000},"freight":{"5":15000},"minimums":{"5":200000},"excess_pct":50,"require_full":true,"deadline":"2027-01-15"}
```

Only optimal and feasible responses with valid checks and a nonempty selection are proposals. Unknown, infeasible, rejected and no_demand are diagnostics. A valid empty check does not certify a purchase. Input changes before publication return 409. Retry with refreshed inputs. Newly generated versions never replace earlier ones.

## Future API sketches

Earlier planning route ideas below are superseded by the implemented routes above. Only implemented paths appear in OpenAPI.

Paths below share the proposed `/api/v1` prefix. Use JSON except for file uploads. Resolve business membership and permissions server-side for each resource. Authentication mechanism, pagination limits and upload limits remain open.

| Method and path | Purpose |
| --- | --- |
| POST /imports | Stage inventory or sales file and return validation report |
| POST /imports/{id}/commit | Apply a validated batch atomically |
| POST /quotes | Upload supplier evidence and create a draft |
| POST /quotes/{id}/confirm | Validate reviewed terms and create a confirmed revision |
| POST /instructions | Capture text or audio and return editable intent |
| POST /instructions/{id}/confirm | Record corrected, confirmed constraints |
| POST /plans | Calculate from confirmed revisions and return validation status |
| GET /plans/{id}/versions/{version} | Read sources, gaps, allocations, charges and current state |
| POST /plans/{id}/versions/{version}/decision | Record explicit human approval or rejection |
| POST /plans/{id}/versions/{version}/execute | Persist orders for an approved current version |
| GET /purchase-orders/{id} | Retrieve persisted supplier order |
| GET /plans/{id}/events | Read cursor-paginated decision and execution history |
| GET /plans/{id}/versions/{version}/summary?language=… | Read localized facts for this version |

Require `Idempotency-Key` for mutating requests. Bind it to caller, business, route, target version and request content. Return the original result on matching retries. Reject conflicting reuse with 409. See [transaction rules](DATABASE.md).

## Synthetic contract examples

A confirmed instruction could contain the following fields. Amounts are integer minor units.

```json
{"currency":"INR","budget_paise":90000,"language":"en","horizon_days":7}
```

A human decision body uses an explicit enum with allowed values `approve` and `reject`. Derive actor identity from authentication.

```json
{"decision":"reject","reason":"Delivery date changed"}
```

Return 201 for created records and 200 for reads or completed updates. Use 401 for missing authentication, 403 for denied actions, 404 for unavailable records, 409 for stale state, 422 for invalid fields and 503 for temporary dependency failures. Never return raw provider errors.

```json
{"error":{"code":"STALE_QUOTE","message":"Review updated supplier terms.","request_id":"demo-001","fields":["quote_revision"]}}
```

## Additional proposed MVP routes

- POST /quotes/{id}/matches/{line}/confirm records evidence and pack conversion.
- POST /plans/{id}/versions/{version}/scenarios returns cost and coverage deltas without purchase authority.
- GET /recommendations and GET /exceptions list alerts and corrective actions.
- POST /exceptions/{id}/resolve revalidates corrections and records the actor.
- GET /plans/{id}/attempts returns authorized redacted provider history.

## Phase 5 agent

All paths below start with `/api/v1/agent` and require the existing bearer token. Conversations and runs are private to their creator within the organization. Every POST needs an Idempotency-Key of 8–80 letters, digits, underscores or hyphens. Reuse the same key and exact input after interruption. Different content conflicts with 409. Only owner and editor can cost, create proposals or simulate. Viewers can ask read questions.

| Method | Path | Contract |
| --- | --- | --- |
| POST | /conversations | Send `{}` for automatic language or `{"language":"te-IN"}`. Returns id and language. |
| GET | /conversations/{id} | Messages, pending fields and active run |
| POST | /conversations/{id}/messages | Send `{"text":"Prepare a proposal for R25 with INR 3000 by 2027-01-15."}` with a future date. Optional language override. Limit 2,000 characters. |
| POST | /conversations/{id}/clarifications | Same shape. Use `{"text":"INR 3200","replace_fields":["budget"]}` to change a confirmed budget. Replacing products replaces the whole list. |
| POST | /conversations/{id}/voice | Raw audio/wav, mono 16-bit PCM, 8–48 kHz, up to 30 seconds and 3,000,000 bytes. Query mode transcribe or codemix. Set reply=true when pending. Use text for explicit replacements. |
| GET | /runs/{id} | State, error code, retries, steps, clarification and validation indicators, metrics and response |
| GET | /runs/{id}/tools | Ordered names, statuses and elapsed milliseconds |
| GET | /runs/{id}/proposal | Reload completed plan or explanation evidence with current freshness |
| POST | /runs/{id}/speech | Synthesize one completed non-diagnostic summary. Replay its key for ready status. |
| GET | /runs/{id}/speech | Private WAV attachment, 404 until available |

Inspect run status even on HTTP 200. Values are running, failed, clarification or completed. A completed simulation can be infeasible. The response includes review_only, issue, source, language, summary, local details and structured evidence. An unsupported command has no executable route. Check conversation pending before choosing the next endpoint. Wrong turn type returns 409, more than 50 turns returns 429, unavailable provider factory returns 503. Speech failure returns 502. Supported locales are en-IN, te-IN, hi-IN, ta-IN and kn-IN.

Planning parameters also accept net_requirements keyed by selected product ID in normalized units and blocked_suppliers as supplier IDs from the captured offers. Omission preserves calculated shortages and the original snapshot format.

## Phase 6 human procurement

Prefix all paths with /api/v1 and send an organization bearer token. All POST requests require an Idempotency-Key of 8–80 ASCII letters, digits, underscores or hyphens. Choose a unique key per human action. Repeating the same request replays the original response. Reusing its key for different input returns 409. GET returns current state. Numeric IDs below are synthetic.

| Method | Path | Input and result |
| --- | --- | --- |
| POST | /plans/{id}/submit | Editor or owner sends `{"version":1}`. Returns review ID and fingerprint. |
| GET | /approvals | Filter by plan_id or status, including pending. Returns review history with optional decision. |
| POST | /approvals/{id}/approve | Owner sends `{}` or `{"comment":"Budget checked"}`. |
| POST | /approvals/{id}/reject | Owner sends `{"reason":"Surplus too large"}`. |
| POST | /approvals/{id}/execute | Owner issues internal orders with no body. Returns review and orders. A different key for an executed review returns existing orders. |
| GET | /approvals/{id} | Review, owner decision and execution evidence. Use plan_id to retrieve the immutable plan. |
| GET | /purchase-orders | Filter by supplier_id or status issued, partial, received or cancelled. |
| GET | /purchase-orders/{id} | Frozen bill, order number, approval link, dates and line balances. |
| POST | /purchase-orders/{id}/cancel | Owner cancels an issued order with no body. |
| POST | /purchase-orders/{id}/receipts | Owner sends `{"lines":[{"line_id":12,"units":10000}]}`. Use quote line IDs and normalized g, ml or piece counts. Up to 32 distinct lines. |
| GET | /procurement-audit | Owner reads correlated events. Optional correlation filter. |

Lists use descending IDs with exclusive before cursor and up to 50 rows, or 100 audit events. All roles can read organization orders and review history. Amounts are integer paise. Review statuses are pending, approved, rejected, expired, stale and executed. Access errors use 401, 403 or 404. Invalid payloads return 422. For 409 inspect the message and refresh state. For a transaction failure or interrupted response retry with the original key. Submission, decision and execution are separate calls.

## Phase 7 operations

GET /api/v1/reconciliation requires an authenticated owner. It returns 403 to other roles. The report has no side effects. A clean synthetic report looks like this.

```json
{"consistent":true,"orders_checked":1,"difference_count":0,"differences":[]}
```

Differences include counter, record_id, expected and recorded. Product IDs identify on_hand, reserved, incoming and committed_units. Quote line IDs identify allocated_packs. Order IDs identify order_units and received_units. The response includes the first 100 differences and the full count. The report checks internal consistency only.

Send one Authorization bearer header with a credential of at most 256 characters. A 401 includes a Bearer challenge. A disabled agent returns 503 with AGENT_UNAVAILABLE. Call core endpoints directly during provider outages. GET /health/ready requires the current migration head. GET /health/live remains independent of persistence. Request readers enforce 256,000 bytes by default, 1,000,000 for CSV, 3,000,000 for WAV and 5,000,000 for PDF. Oversize bodies return 413. API errors carry a server-generated request ID. OpenAPI uses the error envelope for validation and default errors.

## Session, reporting and rehearsal additions

All paths below use `/api/v1`. GET `session` returns absolute expiry, idle policy and demo flag. POST `session/rotate` replaces the calling member's credential once. POST `session/revoke` deactivates it. GET `usage` is owner-only and returns current UTC-day counts, window boundaries and organization limits. These requests need authorization and no body or replay key. Limits can return 429 RATE_LIMITED with Retry-After seconds. Emergency provider shutdown can return 503 PROVIDER_DISABLED.

Only the isolated judge app includes GET `demo/guide` and GET `demo/samples/{sample}`. See [permitted judge operations](OPERATIONS.md#synthetic-judge-sessions-and-reset).
