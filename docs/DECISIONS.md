# Decision register

**Required** means an owner-specified constraint. **Proposed** means a reversible design recommendation. **Open** means evidence or owner input is needed. Record date, evidence, scope and superseded choices when changing status.

| ID | Status | Decision or question | Reason or next evidence |
| --- | --- | --- | --- |
| D01 | Required | Deterministic financial truth and explicit human approval | Prevent unsupported calculations and unintended commitments |
| D02 | Required | Incremental approval, synthetic demo labels and protected credentials | Preserve scope and data boundaries |
| D03 | Proposed | Modular monolith backed by one relational database | Simplifies atomic writes. Revisit if workloads require independent scaling. |
| D04 | Proposed | Immutable plan versions and separate decision and execution commands | Adds a transition but makes stale approval and retry handling explicit |
| D05 | Proposed | INR, whole units and structured imports first | Reduces ambiguity. Validate against real purchasing practices before locking schemas. |
| D06 | Resolved in D17 | Python version, HTTP stack and dependency manager | Resolve and test a minimal environment in Phase 2 |
| D07 | Open | Identity, business roles and data retention | Define owner permissions and privacy boundaries before persistence |
| D08 | Open | Sales windows, safety stock, returns, inbound orders and reservations | Validate sample cases with owners before demand and execution work |
| D09 | Open | Tax, rounding, pack conversions, discounts and delivery constraints | Obtain reviewed examples before quote normalization |
| D10 | Open | Priority weights, partial fulfillment and solver choice | Compare candidate plans against small exhaustive cases and owner preferences |
| D11 | Open | Languages, provider contracts and orchestration | Verify capability, cost and data handling before integration |
| D12 | Open | Hackathon eligibility, deadlines and submission terms | Check official material before committing to a submission |

Keep [technology evaluation](TECH_STACK.md) and [roadmap](ROADMAP.md) aligned with accepted changes.

## Phase 1.1 review

- D13 · Required. R1–R15 define MVP scope. Scenarios and suggestions confer no purchase authority.
- D14 · Open. Agree alias evidence, conversion thresholds, tax recovery, shared freight and rounding residuals. Defaults could reverse supplier rankings.
- D15 · Proposed. Trigger alerts on validated imports. Confirm expiry and deduplication rules and limit simulation costs.
- D16 · Open. Define exception ownership and trace retention. Retries may duplicate charges and traces may reveal commercial terms.

## Phase 2 · 2026-12-25

- D17 · Selected. Python 3.13.1 resolved and passed tests with the [locked stack](TECH_STACK.md). Use uv and synchronous psycopg for a small backend. Revisit concurrency under measured load.
- D18 · Selected. Boot without database credentials for local diagnostics. Fail readiness closed. Use an isolated PostgreSQL cluster for integration tests and loopback-only Compose for development. Keep production database role and TLS policies open.
- D19 · Selected. Use HTTPX directly for the narrow [documented chat subset](AI_WORKFLOW.md). Validate the response and never expose a generic proxy. Live access and broader language quality need separate evidence.
- D20 · Deferred. Add business persistence, permissions and services only alongside real workflows. No frontend implementation before UI/UX approval.

## Phase 3

- D21 · One local user belongs to one organization. Owner-only provisioning and revocation keep access small. Product data uses organization-qualified keys.
- D22 · Count integral pieces, grams or millilitres. Stock updates replace a snapshot and record movement deltas. Reserved units cannot exceed physical stock. Count confirmed inbound once and assume it arrives inside the horizon. Archived SKUs stay unique.
- D23 · Record daily net nonnegative sales, including explicit zero days. For a complete window ending today, round horizon demand up once. Target the larger of reorder level and demand plus safety. Missing days suppress demand estimation and leave only the reorder or safety floor. This baseline ignores seasonality, lost sales, returns, partial days and delayed shipments.

- D24 · Compare supplier INR prices per normalized base unit before charges, with GST and discount percentage, freight per quote, minimum and availability in packs. Sort eligible offers first. No final landed-cost or procurement optimization yet.
- D25 · Exact unambiguous codes, normalized names and aliases may match when units agree. Conflicting codes, unknown codes and partial descriptions stay unassigned until a user confirms. No language model is authorized to select a product.

## Phase 4

- D26 · Adopt [inr-cash-v1](COMMERCIAL.md) for prototype cash budgets. Explicit quote-level inclusive pricing, handling and minimums are required for planning. Legacy unknowns remain excluded.
- D27 · Select bounded depth-first branch-and-bound for small requests. It uses arbitrary precision integer paise, exact Fraction scores and Decimal rounding. This avoids new native packages and permits line rounding and shared charges without linearization. CP-SAT was considered, not installed or benchmarked. Revisit it if real baskets frequently exhaust limits. This search can grow exponentially.
- D28 · Maximize the sum of capped fill fractions separately at priority 3, then 2, then 1. Minimize cash payable, then summed normalized surplus. Deterministic offer and pack traversal breaks remaining ties. Default surplus cap is 100% per shortage to accommodate large minimum packs, adjustable down to zero. No buying items with zero gap. Positive demand requires at least one pack. Full mode requires every gap covered.
- D29 · A supply upper bound and monotone budget cutoff prune branches. Only a finished search may report optimal or infeasible. Hitting 50,000 search nodes or one second yields feasible with a validated incumbent, unknown without one. A no-demand result is distinct. Validation checks feasibility, never proves optimality.

## Phase 5

- D30 · LangGraph 1.3.6 resolved on Python 3.13.1. The locked development environment added 26 installed packages. All 70 earlier tests passed after the dependency change. Use a local graph for bounded branching with application-owned PostgreSQL checkpoints. Keep tracing external to the process disabled.
- D31 · Narrow uploads to 30 seconds of mono PCM16 WAV (8–48 kHz, 3 MB). Use the public models described in [Saaras REST](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) and [Bulbul REST](https://docs.sarvam.ai/api-reference/text-to-speech/convert). The speech adapters accept server-only model settings. Never log their values or raw audio.
- D32 · [Mayura](https://docs.sarvam.ai/api-reference/text/translate-text) fits bounded translation of generic questions without business facts. [Prism](https://docs.sarvam.ai/api/token-factory/models/sarvam-prism) verified one synthetic route but adds no slot extraction. Keep classification as an evaluation option only. Never derive permission from a provider score.

- D33 · Store application checkpoints at node boundaries. Resume only the latest failed or stale turn with matching input, up to two resumptions. Use stable per-tool keys across attempts. This trades extra database writes for recovery after a committed proposal.
- D34 · Require exact source numbers and catalog resolution. An ambiguous supplier or product pauses the graph. A named planning supplier restricts eligibility to that supplier. Soft preferences and currency conversion remain unsupported. Explicit quantities represent net purchases, with calculated gaps retained separately.
- D35 · Constrain 105B explanations to a permutation of verified sentences. This limits prose variety and makes changed amounts, omitted caveats and extra claims detectable. Keep supplier names and detailed local evidence outside the generation prompt.

## Phase 6

- D36 · One review per immutable plan. Any newer version of that request supersedes an unexecuted review. Review validity ends at the server calendar day's end because capture includes the planning date. Confirm business timezone before deployment.
- D37 · Approval reserves nothing. Execution takes the organization write lock, verifies the approval digest, recaptures all planning inputs and independently validates the selected bill. This favors correctness over parallel writes within one organization. A budget applies to its proposal. No shared treasury balance is managed.
- D38 · Preserve external incoming as an operator-maintained field and track internal commitments separately. Consume availability per quote line even after delivery. A replacement quote needs a new plan. Partial receipts are irreversible in this phase.
- D39 · Store successful command responses for actor-scoped retries. A unique review and supplier pair protects issuance across keys. Use savepoints for handled transaction failures. No network calls occur during execution.

## Phase 7

- D40 · Resolve the expected revision from the packaged migration tree. A reachable database with an incompatible schema must fail readiness. Keep liveness independent.
- D41 · Recheck active role and membership after the organization write lock. An initial token lookup can predate a concurrent revocation.
- D42 · Provide read-only reconciliation for owners. Count all differences, return up to 100 and leave corrective writes to a separately reviewed process.
- D43 · Isolate the repeatable evaluation in a temporary Compose project. Keep synthetic provider fixtures and opt-in live runs separate. No new runtime dependency, schema change or hosted service is required.

## Independent backend readiness

- D44 · Bound the existing bearer lifetime and allow rotation, revocation and trusted offline recovery. A single credential per member keeps compatibility but cannot isolate devices or provide MFA. [Managed identity](DEPLOYMENT.md#identity-and-growth-path) remains open.
- D45 · Store atomic counters and expiring admission leases in the same PostgreSQL cluster. Independent reservations survive workflow rollbacks. Account for the additional connection budget and avoid equating attempts with cost.
- D46 · Give each judge a synthetic organization inside a disposable database. Restrict writes and prompts, omit provider credentials and retire the whole project on reset. This validates purchasing and multilingual examples only.
- D47 · Keep the [bounded optimizer](PERFORMANCE.md) and distinguish feasible from proven optimal results. Larger search cases justify further comparison after approval.
- D48 · Separate verification from deployment. A locked backend image and repeatable offline workflow can be reviewed without provisioning a host. Paid services, identity choice and public ingress require separate approval.
