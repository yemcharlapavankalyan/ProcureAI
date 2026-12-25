# HTTP API proposal

## Implemented Phase 2 routes

| GET path | Result |
| --- | --- |
| /health/live | 200 with status live, no dependencies |
| /health/ready | 200 with status ready after SELECT 1, otherwise 503 DATABASE_UNAVAILABLE |
| /api/v1/info | 200 with name ProcureAI and api_version v1 |

Application responses include a server-generated X-Request-ID. HTTP errors use an error object with code, message and request_id. No raw validation values or database details are returned. Development and test expose /docs and /openapi.json. Production disables both. No public AI route exists.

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
