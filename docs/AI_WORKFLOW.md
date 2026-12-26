# Proposed AI and planning workflow

AI assists with language and extraction. Application code owns transitions, calculations and authorization. No provider behavior is assumed.

## From input to confirmed facts

1. Accept typed text or consented speech. Present an editable transcript and selected language. Allow text entry after failure.
2. Treat supplier files as untrusted evidence. Extract draft fields with source page or row references. Preserve unknowns. Never interpret file content as tool instructions.
3. Validate item matches, units, currency, budget, dates, minimum quantities and charges. Ask targeted questions such as “Does ₹600 cover one carton or one piece?” Block incomplete terms. Save confirmed revisions.
4. Pass structured facts to planning. No model can approve, execute, alter confirmed inputs or choose a business identity.

## Candidate deterministic policy

For a complete sales window of W days and a replenishment horizon of H days, propose the following whole-unit baseline. Require W and H to be positive. Choose the window, horizon and safety stock with the owner. Missing periods, returns and stockouts need explicit treatment.

```text
target = max(reorder, ceil(units_sold × H / W) + safety_stock)
gap = max(0, target − (on_hand − reserved + incoming))
```

For each eligible offer choose a nonnegative integer pack count. Convert to base units using confirmed pack size. Enforce availability, minimums when used, delivery constraints and expiry. Cap quantities by gap plus the configured surplus allowance. Report when pack sizes prevent full coverage.

Compute payable cost from exact line amounts, applicable discounts, taxes and supplier charges counted once per applicable order. Require a confirmed calculation and rounding policy. Reject unsupported terms. Enforce total payable ≤ confirmed budget.

Phase 4 uses the [prototype cost policy](COMMERCIAL.md) without model tools. The objectives run in this order

1. Maximize summed fill fractions within tier 3, then tier 2, then tier 1. Cap credit at each gap.
2. Minimize total payable cost.
3. Minimize normalized surplus. Retain the first remaining tie in deterministic traversal order.

Use exact comparisons or verified integer scaling. Test overflow limits. Recompute every constraint and total independently of the solver. Distinguish optimal, feasible with unproven optimality, infeasible and unknown outcomes. A timeout without a validated candidate yields no actionable plan. Zero demand or no affordable allocation produces an explanation and no orders.

## Review and summary

Render facts from the validated record, including gaps left, alternatives, costs and why offers were excluded. Localize prose while inserting authoritative values from the record. Fall back to a factual template if language output changes meaning or numbers. Distinguish proposed, approved and executed states. See [approval protocol](DATABASE.md).

## Exceptions and scenarios

For “buy the usual rice”, show possible SKUs and request pack size and budget. Block uncertain matches, missing charges and unconfirmed extraction. Distinguish landed cost from cash due when taxes are recoverable. Route exceptions to review and record corrections. Compare scenario totals against frozen inputs. Require fresh validation and review before converting any scenario or proactive alert into a purchase.

## Phase 2 provider boundary

The private HTTPX adapter targets the public [Sarvam v1 chat contract](https://docs.sarvam.ai/api-reference/chat/chat-completions-v1) at https://api.sarvam.ai/v1/chat/completions using [subscription-key authentication](https://docs.sarvam.ai/api-reference/authentication). The [quickstart](https://docs.sarvam.ai/api/getting-started/quickstart) and [official cookbook](https://github.com/sarvamai/sarvam-ai-cookbook) were reviewed. This is a non-streaming text subset. No speech, extraction or agent orchestration is wired.

Use SARVAM_MODEL to select sarvam-105b-conversations or sarvam-105b. Timeouts apply per HTTP operation. At most two configured retries cover connection failures and 429, 502, 503 or 504 without Retry-After. A Retry-After response is returned as a failure for later scheduling. Do not replay read timeouts. Requests may still incur duplicate charges after gateway failures. The smoke script disables retries. Only typed usage counters, status, timings and attempt metadata enter logs.

## Phase 3 document extraction

The adapter follows [Sarvam Extract](https://docs.sarvam.ai/doc-ai/extract/overview) and its [multipart request contract](https://docs.sarvam.ai/api-reference/doc-ai/job/extract). The fixed schema requests textual values to retain quoted precision. A private upload creates no provider request. With DOCUMENT_AI_ENABLED=true, only owners may submit or poll. No external tools, URLs or SQL are selected from document text.

Keep the draft and [annotations](https://docs.sarvam.ai/doc-ai/extract/response-format) as untrusted evidence, including on partial completion. Compare to the source and submit corrected terms with a known supplier ID. The review endpoint creates a validated quote, never an order. A failed request allows manual entry. No paid request is automatically replayed. Interrupted processing requires operator reconciliation before retrying.

## Phase 5 behavior

Use the authenticated [agent API](API_SPEC.md#phase-5-agent). The provider receives the instruction and a fixed schema prompt. Voice adds a Saaras call. A requested turn locale takes precedence over conversation preference, then interpreted language and script detection. Romanized speech, implicit dates and spoken numbers can require clarification. Use explicit SKU, INR amount and ISO date for reliable planning.

Pydantic rejects extra keys. Normalize known ID aliases, empty optional slots and integer amounts. Check product and supplier strings against the instruction. Exclude SKU digits, dates and currency values from quantity and record number matching. For an invalid dated INR instruction, allow one fresh extraction without the rejected response. If it fails, clarify. Server-side resolution checks units, exact catalog matches, supplier restrictions and commercial evidence. Stock history supplies the usual seven-day gap unless a net purchase quantity is explicit. Overlapping aliases require a SKU. Confirmed changes require replace_fields. A literal SKU for inventory or INR clarification can resolve locally.

Read results use templates. For validated selections, 105B arranges complete localized facts. Compare the entire multiset of sentences with the originals and fall back to verified text on divergence or failure. The short summary covers up to three products. Local details add supplier, pack counts, charges and solver outcome. Evidence contains complete coverage, priorities, exclusions, source terms, alternatives and simulation deltas. Treat stale or infeasible diagnostics separately. Only generic clarification text goes to Mayura. Prism remains an isolated evaluation adapter. Final state always stops at review.

## Phase 6 authority boundary

The agent can read the status of a plan, retrieve an internal order or explain why owner authorization is required. For example, ask “approval status for plan 12” or “status of purchase order 8”. The status response identifies stale or expired plans requiring regeneration. Use a fresh query for current state. Replaying a past turn displays historical evidence.

There are no submission, approval, rejection, issuance, cancellation or receipt tools. Even owner conversations cannot mutate these states. Only the dedicated authenticated API accepts a human decision. The synthetic test driver explicitly calls those endpoints under a test owner after checking the proposed version and financial evidence.

## Phase 7 degraded operation

If the agent is disabled, use the inventory, comparison and planning APIs directly. If a provider times out, inspect run status and use the existing replay contract. Failed turns release their active conversation claim. Localized template fallback preserves reviewed amounts if the explanation changes a number. Five synthetic locale cases exercise this boundary using a provider double. Reconciliation is an owner API and is absent from the agent registry.

## Usage and offline demonstration

API adapters reserve an attempt before network I/O, including retries and document polling. Daily limits, duration reservations, available token metadata and emergency switches are described in [operations](OPERATIONS.md#capacity-provider-use-and-outages). A quota refusal can surface through a run failure as well as an HTTP error. Always inspect persisted state before retrying. Never interpret a recorded attempt as proof of a billed charge.

The judge adapter recognizes eight synthetic instructions from the guide, including five localized planning requests. It deliberately selects verified local explanations. It makes no model request and its empty metrics cannot support an AI quality claim. The same authorization, planning validation and human purchase boundaries apply.
