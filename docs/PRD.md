# Product requirements

**Status** — Product goals supplied by the owner. MVP capabilities approved. Acceptance examples are proposals. Customer demand, supported languages and import formats still need validation.

## User and outcome

An owner who buys stock from several suppliers needs to decide what to buy with limited cash. The main decision is which shortages to cover now and which to defer. The owner must be able to trace a recommendation to source records and retain control over commitments.

## Proposed MVP acceptance criteria

| ID | Capability | Observable outcome |
| --- | --- | --- |
| R1 | Import inventory and historical sales | Preview accepted rows and row-level errors. A failed batch leaves current stock unchanged. Flag duplicate SKUs within a stock snapshot. |
| R2 | Capture supplier quotations | Review item mapping, units, prices, minimums, validity, lead time, payment and charge terms against source references. Block unresolved costs. |
| R3 | Capture intent | Text and multilingual voice lead to editable instructions with currency, budget, priorities and deadlines. Ask for confirmation of ambiguous values. |
| R4 | Identify shortages | Show current stock, demand window, target and gap by SKU. Flag incomplete history separately from zero sales. |
| R5 | Compare offers | Show comparable unit costs and order-level charges alongside delivery and payment terms. Explain exclusions. |
| R6 | Plan under budget | Return a validated allocation, totals, remaining funds and uncovered quantities or a reason no purchase is feasible. |
| R7 | Explain and decide | Show sources and trade-offs. Allow explicit approval or rejection of a reviewed version. Changes require fresh review. |
| R8 | Record orders | Persist one order per selected supplier for an approved version, exactly once under retries. Rejected plans cannot execute. |
| R9 | Review history | Retrieve plan versions, decisions, actors, timestamps, execution outcome and linked orders within one business. |
| R10 | Summarize | Provide a summary in a selected supported language with verified quantities, currency and order status. |

## Synthetic acceptance example

Assume one SKU, a target of 12 units, 2 on hand and ₹900 available. A offers ₹90 per unit plus ₹100 per order. B offers ₹88 per unit with a minimum of 10. Both quotes are valid, with no further charges. A alone can cover 8 units for ₹820. B covers all 10 for ₹880, leaving ₹20. Under a coverage-first policy, recommend B. Rejection must leave zero orders.

## Boundaries to validate

Start with a single currency (INR), whole units, a structured file format and a human-reviewed quote form. Confirm how customers handle cases versus pieces, returns, taxes, delivery promises and partial coverage before relying on those assumptions. Defer payment, supplier messaging, live ERP sync and autonomous purchasing. Track open choices in [decisions](DECISIONS.md).

## Approved MVP additions

R1–R10 include AI extraction of supplier documents and multilingual text and voice. Structured entry is a fallback. Clarify ambiguous instructions and require confirmation of uncertain extraction and matches.

| ID | Capability | Proposed acceptance check |
| --- | --- | --- |
| R11 | Product matching | Map evidence to a canonical SKU and confirmed pack conversion. Block unresolved matches. |
| R12 | Landed cost | Reconcile discounts, freight, taxes and commercial charges to supplier totals. |
| R13 | What-if simulation | Vary budget or availability and show cost and shortage deltas without changing the baseline. |
| R14 | Proactive recommendations | Surface evidence-backed shortage alerts after stock changes and suppress duplicates. |
| R15 | Exception handling and AI observability | Show blocking issues and corrective actions. Trace attempts, latency, outcomes and available usage without raw prompts. |

Secondary scope covers demand forecasting, supplier risk intelligence, negotiation assistance, advanced impact simulation and advanced analytics.

Future scope excludes supplier messaging, telephone interactions, ERP integrations, invoice reconciliation, enterprise multi-tenant deployment and subscription billing from the MVP.
