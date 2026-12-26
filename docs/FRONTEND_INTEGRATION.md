# Frontend integration contract

This is a client reference for the implemented backend. The production server hides /docs and /openapi.json. Inspect the development schema for exact request constraints and typed responses. Some routes return plain dictionaries or ORM objects. Their success shapes are documented below. Consume only the specified fields and tolerate additional metadata.

## Access and transport

Use HTTPS outside local development. The development origin defaults to http://127.0.0.1:8000. Send exactly one `Authorization: Bearer <credential>` header on private requests. Do not send user, organization or role as authorization. No login form, refresh cookie, public signup, password or OIDC flow exists. The operator provisions the first owner. Owners invite editors and viewers. Token responses are shown once. Avoid persistent browser storage, query strings, analytics, logs and third-party scripts. Prefer a trusted backend-for-frontend session boundary in a later approved design. Clear sensitive state on logout, tenant change or 401. The bearer credential represents the member across devices. Rotation replaces it everywhere. A dropped rotation response requires recovery. Session expiry is absolute with a separate idle cutoff. See [operations](OPERATIONS.md).

The inventory uses Public, Read (all authenticated members), Write (owner or editor) and Owner. Personal operations require the creating actor. Agent read questions are available to all roles, with writer checks for costs, creation and simulation. Conversation and speech records are private to their creator. An owner must explicitly approve and separately issue each reviewed version. No agent tool performs those commands.

The tables use [] for arrays, ? for optional fields, null for absent values and ISO dates. IDs and normalized quantities are integers. Send decimal prices, rates and fractional pack sizes as base-10 strings. Planning budgets and bill amounts use integer paise. Avoid binary floating-point conversion. Compare displayed totals with the returned evidence. Treat all supplier and AI content as untrusted plain text.

## Operation inventory

All paths are absolute. Every path parameter represents an integer ID except the import kind (inventory or sales) and the two demo PDF names. Body names reference the field tables. Query parameters are optional. K means an Idempotency-Key header is required. A dash means no body. Status codes shown are successful responses. Demo routes exist only in rehearsal mode.

| Method and path | Access | Body | Query | K | Response |
| --- | --- | --- | --- | --- | --- |
| `GET /api/v1/demo/guide` | Read | – | – | – | 200 Guide |
| `GET /api/v1/demo/samples/{sample}` | Read | – | – | – | 200 PDF |
| `GET /health/live` | Public | – | – | – | 200 Health |
| `GET /health/ready` | Public | – | – | – | 200 Health |
| `GET /api/v1/info` | Public | – | – | – | 200 Info |
| `GET /api/v1/me` | Read | – | – | – | 200 Me |
| `POST /api/v1/members` | Owner | Member | – | – | 201 Invitation |
| `DELETE /api/v1/members/{member_id}` | Owner | – | – | – | 200 Revoked |
| `GET /api/v1/audit` | Owner | – | – | – | 200 Audit[] |
| `GET /api/v1/session` | Read | – | – | – | 200 Session |
| `POST /api/v1/session/rotate` | Read | – | – | – | 200 Rotation |
| `POST /api/v1/session/revoke` | Read | – | – | – | 200 Revoked |
| `GET /api/v1/usage` | Owner | – | – | – | 200 Usage |
| `POST /api/v1/inventory` | Write | Item | – | – | 201 Product |
| `GET /api/v1/inventory` | Read | – | q, category, offset, limit | – | 200 Product[] |
| `GET /api/v1/inventory/{product_id}` | Read | – | – | – | 200 Product |
| `PUT /api/v1/inventory/{product_id}` | Write | Item | – | – | 200 Product |
| `DELETE /api/v1/inventory/{product_id}` | Write | – | – | – | 200 Archived |
| `GET /api/v1/inventory/{product_id}/movements` | Read | – | – | – | 200 Movement[] |
| `POST /api/v1/imports/{kind}` | Write | text/csv | – | – | 200 Batch |
| `GET /api/v1/shortages` | Read | – | window, horizon | – | 200 Shortage[] |
| `GET /api/v1/inventory/{product_id}/sales` | Read | – | limit | – | 200 Sale[] |
| `GET /api/v1/suppliers` | Read | – | – | – | 200 Supplier[] |
| `POST /api/v1/suppliers` | Write | Profile | – | – | 201 Supplier |
| `POST /api/v1/suppliers/{supplier_id}/catalog` | Write | CatalogEntry | – | – | 201 Listing |
| `GET /api/v1/suppliers/{supplier_id}/catalog` | Read | – | – | – | 200 Listing[] |
| `GET /api/v1/quotes/{quote_id}` | Read | – | – | – | 200 Quote |
| `POST /api/v1/quotes` | Write | Quotation | – | – | 201 Quote |
| `POST /api/v1/quote-items/{line_id}/confirm` | Write | Confirmation | – | – | 200 Line |
| `GET /api/v1/inventory/{product_id}/comparison` | Read | – | – | – | 200 Comparison[] |
| `GET /api/v1/recommendations` | Read | – | – | – | 200 Recommendation[] |
| `POST /api/v1/landed-cost` | Write | Basket | – | – | 200 Bill |
| `POST /api/v1/procurement-requests` | Write | Parameters | – | yes | 200 Request |
| `POST /api/v1/procurement-requests/{pk}/plans` | Write | – | – | yes | 200 Plan |
| `GET /api/v1/plans/{pk}` | Read | – | – | – | 200 Plan |
| `GET /api/v1/plans/{pk}/validation` | Read | – | – | – | 200 Check |
| `GET /api/v1/plans/{pk}/costs` | Read | – | – | – | 200 Bill |
| `POST /api/v1/plans/{pk}/simulations` | Write | Changes | – | yes | 200 Scenario |
| `GET /api/v1/simulations/{pk}` | Read | – | – | – | 200 Scenario |
| `GET /api/v1/simulations/{pk}/comparison` | Read | – | – | – | 200 Delta |
| `POST /api/v1/agent/conversations` | Personal | Start | – | yes | 200 Conversation |
| `GET /api/v1/agent/conversations/{pk}` | Personal | – | – | – | 200 History |
| `GET /api/v1/agent/runs/{pk}` | Personal | – | – | – | 200 Run |
| `GET /api/v1/agent/runs/{pk}/tools` | Personal | – | – | – | 200 Tool[] |
| `GET /api/v1/agent/runs/{pk}/proposal` | Personal | – | – | – | 200 Plan |
| `POST /api/v1/agent/conversations/{pk}/messages` | Personal | Turn | – | yes | 200 Run |
| `POST /api/v1/agent/conversations/{pk}/clarifications` | Personal | Turn | – | yes | 200 Run |
| `POST /api/v1/agent/conversations/{pk}/voice` | Personal | audio/wav | mode, reply | yes | 200 Run |
| `GET /api/v1/agent/runs/{pk}/speech` | Personal | – | – | – | 200 WAV |
| `POST /api/v1/agent/runs/{pk}/speech` | Personal | – | – | yes | 200 Speech |
| `POST /api/v1/plans/{pk}/submit` | Write | Submission | – | yes | 200 ReviewView |
| `POST /api/v1/approvals/{pk}/approve` | Owner | Approval | – | yes | 200 ReviewView |
| `POST /api/v1/approvals/{pk}/reject` | Owner | Rejection | – | yes | 200 ReviewView |
| `POST /api/v1/approvals/{pk}/execute` | Owner | – | – | yes | 200 Evidence |
| `GET /api/v1/approvals` | Read | – | plan_id, status, before | – | 200 ReviewView[] |
| `GET /api/v1/approvals/{pk}` | Read | – | – | – | 200 Evidence |
| `GET /api/v1/purchase-orders` | Read | – | supplier_id, status, before | – | 200 OrderView[] |
| `GET /api/v1/purchase-orders/{pk}` | Read | – | – | – | 200 OrderView |
| `POST /api/v1/purchase-orders/{pk}/cancel` | Owner | – | – | yes | 200 OrderView |
| `POST /api/v1/purchase-orders/{pk}/receipts` | Owner | Receipt | – | yes | 200 OrderView |
| `GET /api/v1/procurement-audit` | Owner | – | before, correlation | – | 200 Event[] |
| `GET /api/v1/reconciliation` | Owner | – | – | – | 200 Reconciliation |
| `POST /api/v1/documents` | Write | application/pdf | – | – | 201 Document |
| `GET /api/v1/documents/{pk}` | Read | – | – | – | 200 Document |
| `POST /api/v1/documents/{pk}/extract` | Owner | – | – | – | 200 Document |
| `POST /api/v1/documents/{pk}/review` | Write | Quotation | – | – | 200 Quote |

## JSON field definitions

These fields come from the route models. The default applies when omitted. The general object fields in approval and order views use the evidence structures described below.

| Model | Fields |
| --- | --- |
| Approval | comment? string or null |
| Balance | line_id integer, product_id integer, units integer, received integer, outstanding integer |
| Basket | deadline date, items PurchaseLine[] |
| CatalogEntry | product_id integer, code string |
| Changes | budget_paise? integer or null, deadline? date or null, blocked? integer[], priorities? object, requirements? object, prices? object, minimums? object, freight? object, excess_pct? integer or null, require_full? boolean or null |
| Confirmation | product_id integer |
| DecisionView | actor integer, outcome approved/rejected, created date-time, note string or null, fingerprint string |
| Difference | counter on_hand/reserved/incoming/committed_units/allocated_packs/order_units/received_units, record_id integer, expected integer, recorded integer |
| ErrorDetail | code string, message string, request_id string |
| ErrorResponse | error ErrorDetail |
| Event | id integer, org_id integer, actor integer, target integer, action string, created date-time, changes object or null, correlation string or null |
| Evidence | review ReviewView, orders OrderView[] |
| Health | status live/ready |
| Info | name? string = ProcureAI, api_version? string = v1 |
| Item | on_hand integer, incoming? integer = 0, reserved? integer = 0, sku string, name string, category string, aliases? string[], unit piece/g/ml, pack_size? integer = 1, reorder? integer = 0, safety? integer = 0 |
| Member | name string, role editor/viewer |
| Offer | sku? string or null, description string, unit kg/g/ml/l/piece, size number or string, price number or string, available? integer or null, moq? integer or null, lead_days? integer or null, gst? number or string or null, discount? number or string or null |
| OrderView | id integer, org_id integer, number string, supplier_id integer, quote_id integer, actor integer, review_id integer, plan_id integer, version integer, request_id integer, expected date, created date-time, status issued/partial/received/cancelled, bill object, lines Balance[] |
| Parameters | budget_paise integer, net_requirements? object, blocked_suppliers? integer[], product_ids integer[], deadline date, priorities? object, horizon? integer = 7, window? integer = 7, excess_pct? integer = 100, require_full? boolean = False |
| Profile | name string, city string |
| PurchaseLine | line_id integer, packs integer |
| Quantity | line_id integer, units integer |
| Quotation | supplier_id integer, reference string, issued date, valid_until date, freight? number or string or null, terms? string or null, gst_inclusive? boolean or null, handling? number or string or null, minimum_order? number or string or null, lines Offer[] |
| Receipt | lines Quantity[] |
| Reconciliation | consistent boolean, orders_checked integer, differences Difference[], difference_count integer |
| Rejection | reason string |
| ReviewView | id integer, org_id integer, plan_id integer, request_id integer, version integer, status pending/approved/rejected/executed/expired/stale, fingerprint string, actor integer, created date-time, expires date, total integer, policy string, selection object[], decision DecisionView or null |
| Start | language? en-IN/te-IN/hi-IN/ta-IN/kn-IN or null |
| Submission | version integer |
| Turn | text string, language? en-IN/te-IN/hi-IN/ta-IN/kn-IN or null, replace_fields? array of products/supplier/avoid/reference/budget/currency/deadline/language/require_full/excess_pct/items |

## Other response shapes

The following entries expand the remaining operation aliases. Fields joined with + are merged into one object. Owned means integer id and org_id. Treat timestamps without offsets as server-local values until a timezone is agreed. Nullable evidence can be absent on diagnostic paths.

| Alias | JSON fields or representation |
| --- | --- |
| Me | organization (ID), id, name, role (owner/editor/viewer) |
| Invitation / Revoked | id and token (string) / revoked (true) |
| Session / Rotation | expires_at, idle_minutes, demo (boolean) / token and expires_at |
| Audit | Event above, including nullable correlation and changes |
| Usage | window_start_utc and reset_utc (epoch seconds), counters and limits (string to integer maps). Missing counters mean no recorded use this window. See [operations](OPERATIONS.md). |
| Guide | synthetic (true), provider, expires_at, messages (string[]), purchase_scenarios (Parameters[]), sample_pdfs (string[]), review_text |
| PDF / WAV | Binary application/pdf or audio/wav attachment, no JSON wrapper |
| Product / Archived | Owned + Item + active (boolean) / archived (true). Do not depend on a committed field here. |
| Movement | Owned + product_id, actor, delta, inbound_delta, reserved_delta, reason, created |
| Sale / Batch | Owned + product_id, day, quantity / imported (count) |
| Shortage | product_id, sku, unit, available, incoming, committed (when nonzero), projected, reorder, safety, observed_days, window, horizon, sold, demand (nullable), source, target, shortage, priority |
| Supplier / Listing | Owned + Profile / Owned + CatalogEntry + supplier_id |
| Quote | Quotation with id, decimal strings and Line[] replacing lines |
| Line | Offer + id, product_id (nullable), remaining_packs (nullable), base_unit, pack_units, match (evidence object including confidence) |
| Comparison | Line + quote_id, supplier (name), valid_until, terms, gst_inclusive, handling, minimum_order, freight, issues (string[]), eligible (boolean), base_price_per_unit (decimal INR string) |
| Recommendation | code, action, evidence (stock record or matching evidence), optional quote_id, line_id, product_id and valid_until |
| Document | id, status, sha256, draft (Extraction or null), failure (code or null), quote_id (nullable) |
| Extraction | result with nullable strings supplier, reference, issued, valid_until, freight, terms, lead_days, discount and nullable lines array of sku, description, size, unit, price, available, moq, gst (all nullable strings). annotations is a nullable evidence object. |
| Request | id, parameters (Parameters), created |
| Plan | id, request_id, version, created, kind (proposal/diagnostic), stale (boolean), snapshot, result |
| Scenario | id, plan_id, created, kind (simulation), snapshot, result, comparison (Delta) |
| Delta | original and simulated each have status, cost, remaining, suppliers (ID[]), coverage. Also cost_delta, remaining_delta, quantity_deltas (product, units, fulfilled, unfulfilled), added_suppliers, removed_suppliers and constraints (Changes). |
| Check | stale + validation below |
| Conversation | id, language (locale or auto) |
| History | id, pending (intent or null), active_run (ID or null), messages in order, each Owned + run_id, conversation_id, role (user/assistant), body (text), created |
| Run | id, conversation_id, status, error (nullable code), response (nullable Answer), retries, steps (names), metrics (provider attempt summaries when available), clarifications (0/1), validation_failed and audio_ready (booleans) |
| Answer | summary, details, language, detected (nullable), issue (nullable), action, source, evidence (action-specific data or null), review_only (true) |
| Tool / Speech | Owned + run_id, tool, status and elapsed_ms / ready (true) |

### Reading commercial evidence

- Snapshot contains org, today, policy, parameters, inventory, offers, sources and blocked. It preserves stock evidence, normalized offer terms and original references. Treat it as read-only. The server checks live data on subsequent actions.
- Result has status, selection, validation and config. Normal results also contain stop, visited, elapsed_us, excluded, objective, bill and explanations. A rejected result may only supply solver_status and the failure details. Each selection in a plan or review has line, supplier, quote, product, packs and units. IDs refer to the frozen source.
- Validation has valid, errors and checked_selection, with remaining (paise) and coverage when computed. Each coverage row has product, unit, priority, required, ordered, fulfilled, unfulfilled and surplus. Read proof status independently from validity.
- Bill has policy, currency (INR), scale (paise), totals and orders. Totals cover gross, discount, taxable, gst, goods, freight, handling and landed. Each entry of orders, also used as OrderView.bill, has supplier, quote, minimum, freight, handling, goods, landed and lines. Each line has line, product, packs, units, unit, price, gst_bps, discount_bps, inclusive, the same amount fields as totals, and paise_per_unit as a decimal string. Use integer totals from the server. See [commercial policy](COMMERCIAL.md).

## Client workflows

**Reads and lists.** Inventory defaults to offset 0 and limit 30 (1–100), ascending ID. Search q is a case-insensitive substring of name, SKU or aliases. Category is exact. Reset pagination when filters change. Sales returns the latest 30 by default (1–365). Movements and audit return the latest 100. Shortages includes zero gaps, with window 1–365 and horizon 1–90 days, both default 7. Incomplete history is flagged and demand can be null. Reviews and orders are newest first, at most 50 rows. Use the last ID as the exclusive before cursor, preserve filters, stop on a short page and refresh the first page after writes. Procurement audit works similarly with up to 100 rows and a correlation filter. Other arrays have no pagination controls or total count. Retain returned IDs. There is no general conversation, plan, document or quote listing API.

**Writes and retries.** Send JSON by default, maximum 256,000 bytes. For each operation marked yes generate a fresh random `Idempotency-Key` of 8–80 ASCII letters, digits, underscores or hyphens. Keep it with the exact action, parent, actor and body through uncertain delivery. Replay unchanged after checking current state. New intent or version needs a new key. A changed body may conflict. A replay can return historical evidence, so reload before deciding. Never retry an unkeyed write blindly, especially credential rotation, invite or extraction. Missing and empty bodies are distinct. Use `{}` for approval without comment. Use no body for execution.

**Stock and quotes.** Use raw UTF-8 `text/csv` up to 1,000 rows and 1,000,000 bytes, with [inventory headers](../backend/tests/fixtures/synthetic/inventory.csv) or `sku,day,quantity`. Batches are insert-only and atomic. PUT replaces stock including reserved and external incoming. Keep SKU and unit unchanged. Internal order commitments are separate. Only archive empty eligible inventory. Enter reviewed quotes or use document review, confirm uncertain lines against the SKU and unit, inspect exclusions and use landed cost for a basket. Base price ignores commercial charges. See [request examples](API_SPEC.md).

**Documents.** Upload the raw `application/pdf` body up to 5,000,000 bytes. Keep the original privately for comparison. Save the returned ID. GET reads status only. From uploaded, an authorized owner explicitly calls extract once. During processing, wait and GET. For pending, a further explicit extract call polls the known job and may use provider quota. Avoid automatic tight loops. Review the draft against the original, correct all terms, select a supplier and send a full Quotation to review. Manual review also works from uploaded or failed. Success returns Quote and moves the document to confirmed. Duplicate uploads can conflict. Escalate stuck processing to an operator. There is no general original-file download.

**Conversation.** Start with `{}` or a supported language. Send text of 1–2,000 characters. Wait for a single turn at a time and inspect status even on 200. Refresh history and run after a disconnect. For running, wait with bounded backoff. For clarification, read pending and send the next answer to clarifications only when pending is set. Use replace_fields to overwrite specified earlier fields. An unsupported command may leave no pending intent. For failed, inspect error and resolve provider or input problems before resuming. Only the latest eligible failed or five-minute-interrupted turn can resume with the original key and input, at most twice. Completed responses are advisory. Fetch fresh proposal evidence for completed plan or explain runs. Never infer authorization from text. After 50 runs start a new conversation.

**Voice.** Send raw mono PCM WAV (16-bit, 8–48 kHz, at most 30 seconds and 3,000,000 bytes). Use mode transcribe (default) or codemix and reply=true only for a pending clarification. Preserve bytes for a deliberate retry while the request is active. Avoid retaining recordings unnecessarily. Use text for explicit corrections. For a completed non-diagnostic answer, POST speech once, then GET speech with the same member's bearer header. Release any playback URL after use. Missing audio returns 404. Keep text usable on speech failure. Voice, live document extraction and generative answers depend on operator configuration.

**Purchasing.** Save Parameters with 1–16 distinct active products and at most 32 matched offers, including expired lines. Use product IDs as string keys for priorities (1–3, highest 3) and net_requirements (base units). A plan generation saves a new version. Review only fresh, valid, nonempty optimal or feasible selections. Feasible has no optimality guarantee. Treat no_demand, infeasible, unknown and rejected as diagnostics. What-if simulations use frozen inputs. Key requirements by product, prices by line, minimums and freight by quote, all price overrides in paise. Simulations cannot be issued.

1. Submit the displayed version and record the review ID. Reload evidence, compare fingerprint, policy, selection, balance and dates. Pending can be rejected with a reason or approved by an owner. Surface stale and expired states and regenerate after any rejection or loss of freshness.
2. Require a separate explicit owner execution on the approved review. Success returns executed evidence and internal issued orders. No dispatch or payment occurs.
3. Only an issued order can be cancelled. Receive positive base units against up to 32 distinct quote line IDs within outstanding balances. Issued can become partial or received. Partial permits further receipts up to received. Cancelled and received are terminal. Refresh inventory, order and reconciliation after writes. A reconciliation difference needs investigation.

## Response handling

| State | Client behavior |
| --- | --- |
| Loading or unknown outcome | Keep the outstanding key, disable duplicate actions and reload authoritative state before retrying. Discard late results from another account. |
| Empty | Distinguish no rows, no eligible offers, unavailable evidence and zero demand. Preserve filters and diagnostic reasons. |
| Success | Confirm persisted IDs, human decision and actual returned status. Keep review separate from execution. |
| 400, 413, 415, 422 | Check syntax, size, media type or schema. INVALID_BATCH adds error.rows with row, code and optional fields. Fix before retrying. |
| 401, 403, 404 | Clear invalid sessions, check permissions or feature availability, and handle absent or inaccessible records without probing other tenants. |
| 409 | Reload current version and state. Resolve key reuse, incomplete work, duplicates or stale inputs. Do not switch keys just to bypass a conflict. |
| 429 | For RATE_LIMITED respect Retry-After in seconds. TURN_LIMIT needs a new conversation. |
| 500, 502, 503 or transport failure | Preserve the request ID, offer deterministic routes or text fallback and check persisted state. Avoid automatic provider resubmission. |

Application errors use `{"error":{"code":"…","message":"…","request_id":"…"}}`. Use X-Request-ID for support. Handle a proxy response without JSON. Production CORS must explicitly allow the client origin. Judge access is further restricted as described in [operations](OPERATIONS.md). No streaming, public registration, customer retention controls or browser authentication integration is included.
