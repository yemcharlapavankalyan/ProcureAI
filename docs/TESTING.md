# Verification plan

## Phase 1

Check the requested file inventory, nonempty Markdown titles, relative links, fenced JSON examples and blank environment values. Use Git ignore probes for local configuration, private inputs, build artifacts and tracked examples. Inspect untracked files before committing. Phase 1 had no runtime tests.

## Phase 2

Use the [backend commands](../README.md). HTTPX ASGI transport exercises the app with its lifespan. MockTransport isolates provider errors, usage, retries and redaction. The optional PostgreSQL test creates a temporary table and verifies rollback. Use a dedicated database. The independent live smoke script has no automatic retries and validates a response shape only.

## Proposed test layers

| Area | Cases | Expected evidence |
| --- | --- | --- |
| Imports and shortages (R1, R4) | Duplicate rows, unknown SKU, missing days, zero sales, fractional demand and failed batch | Row diagnostics, unchanged prior stock on failure and exact gap |
| Quotes and instructions (R2, R3, R5) | Mixed packs, missing charges, ambiguous speech and expired offer | Source-linked corrections or blocked planning |
| Planning (R6) | Exact budget, one paise short, shared fees, minimums, ties, no stock gap, overflow and timeouts | Independent recomputation and agreement with exhaustive search on small instances |
| Decisions and orders (R7–R9) | Rejection, stale version, role revocation, competing requests, failure after first insert and lost response | No unauthorized or partial writes, one set of orders and matching audit records |
| Languages (R3, R10) | Synthetic multilingual inputs, changed numerals, code-switching and provider outage | Human language review, preserved facts and working manual fallback |
| Security | Cross-business records, malformed uploads, injected instructions and secret-like dummy markers | Denied access, bounded failure and redacted logs |

Use Pytest. Keep domain tests independent of the HTTP layer. Run transaction and migration tests against isolated PostgreSQL. Use provider doubles by default and report separately any explicitly approved live checks. Test UI keyboard access, small screens and supported scripts.

## End-to-end acceptance

Replay the [synthetic example](PRD.md) through import, quote review, planning and decision. Verify a ₹900 budget yields ₹880 payable and ₹20 remaining. Reject and confirm zero orders. Generate a fresh version, approve and execute twice with the same key. Expect one supplier order and one execution event. Change the quote before executing a separate approved plan and expect a conflict.

Record commands, environment, counts, failures and skipped tests in [progress](PROGRESS.md). Collect latency and accuracy measurements only with documented inputs and reproducible methods.

## Additional acceptance cases

R11–R12 require confirmed carton conversions, blocked ambiguous matches and exact freight reconciliation. For R13 lower the sample budget to ₹850. Expect eight units from A for ₹820, two uncovered and no baseline changes. For R14–R15 replay an import twice, expect one alert, simulate a timeout and verify sanitized attempt history and corrective actions.

## Phase 3 verification

Migrate a dedicated Compose database before enabling RUN_POSTGRES_TESTS. Tests create randomized synthetic organizations and persist test rows. Never target a shared production database. The suite checks scope isolation through HTTP and direct FK violations, revoked keys, stock constraints, movement deltas, aliases, CSV rollback, daily sales, shortages, expired prices, review gates and private file handling.

Run the fixed PDF smoke test separately only when approved. Compare the reported supplier, reference, line count, descriptions and price flags against [SYN-101](../backend/tests/fixtures/synthetic/SYN-101.pdf). This is one extraction sample, not a reliability benchmark. No customer data is required.

## Phase 4 evaluation

Run the standard and PostgreSQL suites from the [README](../README.md). Use only a disposable database for round trips. Upgrade to head, downgrade to 30e4f12197f8, upgrade again and run alembic check.

- test_commercial verifies inclusive and exclusive tax, half-up boundaries, fees, missing inputs and minimum order values.
- test_optimizer compares the branch-and-bound rank to independent exhaustive counts on 80 deterministic seeded cases. The oracle separately calculates tax, discount, shared fees, quantity and affordability. It also tests exact budget boundaries, missing supply, priority, incumbent cutoffs and deliberate tampering.
- test_proposals exercises version replay, concurrent retries, cross-organization denial, corrupt proposals, stale inventory and quote evidence, non-mutating scenarios and the [synthetic scenario matrix](../backend/tests/fixtures/synthetic/scenarios.json).
- Run python -m procureai.evaluate from backend/ in the locked environment. It asserts 100 repetitions for each of two known budget cases and reports median and nearest-rank p95 of solver search microseconds. Timing excludes HTTP, DB, final bill formatting and validation. It is not an end-to-end latency estimate.

## Phase 5 checks

In backend with the locked environment, run `ruff check .`, `ruff format --check .` and `pytest -q`. For integration use an isolated PostgreSQL database, migrate to head and set RUN_POSTGRES_TESTS=1. On disposable data only, downgrade to e85cd97d4239, upgrade to head and run `alembic check`. Tests use synthetic responses, including an interruption after proposal commit, altered explanation, malformed arguments, unsupported actions and cross-tenant requests.

Only with permission for billable Sarvam calls, a configured local key and a disposable migrated database, run `APP_ENV=test uv run --locked python -m procureai.agent_eval`. Each run seeds a new synthetic organization. The ten cases in intent_eval.py use a deadline 20 days ahead at runtime. Check ten records, including any missing cases, and inspect intent_match, tools_match, task_match, metrics and explanation source. The benchmark intentionally expects one missing-budget question and one infeasible simulation. A successful HTTP response alone is insufficient. Calling evaluate with an existing private audio directory additionally requests up to five spoken summaries. No speech requests are part of default pytest.

## Phase 6

Use a disposable PostgreSQL instance and the Phase 5 test commands. Roll back 3dfd6f754045 to e23a0c486acf and reapply on disposable data only. The order tests exercise concurrent approvals, competing plans, duplicate execution, simultaneous receipts, tampered versions, changed terms and rollback after flushed stock changes. The append-only test attempts a decision update inside a transaction that must abort.

For an explicitly authorized live check only, use a migrated synthetic database and a private configured Sarvam key. From backend run `APP_ENV=test RUN_POSTGRES_TESTS=1 LIVE_SYNTHETIC_OWNER=1 uv run --locked pytest -q -s tests/test_agent.py::test_owner_workflow`. The synthetic driver asserts the SKU, validation and expected total before performing distinct owner requests in its new organization. This exercises the API boundary without any supplier or payment connection. Keep LIVE_SYNTHETIC_OWNER unset for routine tests.

## Phase 7 backend check

From backend with Docker Compose available, run the following.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
RUN_POSTGRES_TESTS=0 uv run --locked pytest -q
uv run --locked python scripts/verify_backend.py
```

The script creates a random Compose project with a loopback port and generated database password. It selects test mode, disables live provider flags and uses an offline placeholder key. It checks migration rollback, failed readiness on an older schema, upgrade, schema drift, PostgreSQL tests, a custom-format dump and transactional restore into a second database. It compares ordered public table rows and sequence values, then runs readiness, rollback and acceptance tests on the restored copy. The dump stays in the temporary container. The finally block removes that project and volume. Never point individual write tests at production.

To remeasure the four-tenant sample on a separately migrated disposable database, run `RUN_POSTGRES_TESTS=1 uv run --locked pytest -q -s tests/test_integration.py::test_isolated_burst`. Four rounds each issue eight concurrent pairs. Time per pair covers a conversation creation or retry followed by a profile read through HTTPX ASGI transport. Percentiles use nearest rank. Cross-tenant probes are separate. Default tests use synthetic model responses. The opt-in live Phase 6 procedure requires separate authorization.

## Backend readiness checks

Run these in backend with Python 3.13, uv and Docker Compose available. Use only synthetic data.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
RUN_POSTGRES_TESTS=0 uv run --locked pytest -q
uv run --locked python scripts/verify_backend.py
uv run --locked python scripts/judges.py --verify
uv audit --locked
```

The [workflow](../.github/workflows/backend.yml) runs for pull requests, main pushes and manual dispatch with read-only contents access. It scans reachable patches with Gitleaks, installs locked packages, exercises the disposable database, verifies the built runtime through loopback and checks locked dependency advisories. Advisory retrieval needs network access. No live Sarvam credential or deploy step is present. Hosted results require publishing that workflow. Review pinned actions and base image digests regularly.

[test_readiness.py](../backend/tests/test_readiness.py) covers credential expiry, rotation, revocation and recovery, shared counters across app instances, provider retries and metadata, disabled calls, upload and extraction caps, and restricted judge access. [The operation inventory regression](../backend/tests/test_contract_inventory.py) checks method and path parity with the combined FastAPI schema. Response semantics still require review when handlers change. See [benchmark reproduction](PERFORMANCE.md#reproduce) for the separate timing workload.
