# HTTP API proposal

## Implemented Phase 2 routes

| GET path | Result |
| --- | --- |
| /health/live | 200 with status live, no dependencies |
| /health/ready | 200 with status ready after SELECT 1, otherwise 503 DATABASE_UNAVAILABLE |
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
{"supplier_id":1,"reference":"SYN-101","issued":"2026-01-01","valid_until":"2027-12-31","freight":"350.00","terms":"Net 15","lines":[{"sku":"R25","description":"Sona Masoori Rice","unit":"kg","size":"25","price":"1250.00","available":40,"moq":2,"lead_days":4,"gst":"5","discount":"0"}]}
```

## Proposed procurement API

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
