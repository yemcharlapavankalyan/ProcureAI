# Project progress

**Current milestone** — Phase 7 published. [Backend readiness](#backend-readiness-verification) verified locally. Frontend and external deployment await separate approval.

## Phase 1 baseline

The workspace was empty and had no Git repository. Initialized a local repository on main. No commit, remote, scaffolding, dependency installation or external service setup.

Observed on Darwin arm64 using local version commands

| Tool | Version |
| --- | --- |
| Git | 2.54.0 |
| Python | 3.13.1 |
| Node.js | 22.18.0 |
| npm | 10.9.3 |
| Docker CLI | 29.10.1 |
| PostgreSQL client (psql) | 18.4 |

CLI versions establish availability only. Docker daemon readiness, database server availability, dependency compatibility and provider access were unchecked at this milestone.

## Deliverables

Root guidance, environment template and ignore rules accompany twelve documents indexed in the [README](../README.md). Designs and synthetic examples describe future behavior.

## Verification

Phase 1 complete. Local Python assertions and Git checks passed.

- Git listed exactly the 16 expected untracked files. All were nonempty. Markdown titles and fence pairing passed.
- All 34 relative links resolved and all three JSON examples parsed.
- All four proposed environment settings were blank. Git correctly handled 11 ignored paths and two intentionally visible paths.
- Arithmetic checks confirmed the synthetic supplier costs, the budget cutoff for supplier A and the ₹20 remainder for B.

No application tests existed in Phase 1. The arithmetic checks validate the example only. No solver was run.

## Phase 1.1

Phase 1 approved. Expanded MVP acceptance criteria, separated secondary and future capabilities and revised phase gates. Phase 2 authorized.

## Phase 2 initial checks · 2026-12-25

Local checkpoints 4d04b9b and d1a6b5d preserve Phases 1 and 1.1. Backend modules, Compose, Alembic, environment template, lockfile and tests are described in the [README](../README.md). No deployment or remote.

- Python 3.13.1 and uv 0.13.0 resolved and synced the [locked dependencies](TECH_STACK.md). No fallback needed. pip3 and Homebrew also present.
- Docker Compose 5.8.1 passed `docker compose config -q` using a synthetic password. Docker Desktop socket unavailable. Container launch and image pull unverified.
- Default PostgreSQL port 5432 accepted an unsandboxed readiness probe. Integration tests used a separate local PostgreSQL 18.4 cluster with a private Unix socket. Verified SELECT 1, transaction rollback and successful Alembic upgrade head, current and check with no application revisions. Test server stopped.
- Uvicorn loopback probes returned 200 with request IDs for /health/live, /health/ready, /api/v1/info, /docs and /openapi.json. Tests also verify sanitized 503 failures.
- Pytest default run passed 18 with one PostgreSQL skip. RUN_POSTGRES_TESTS=1 passed all 19. Provider requests were mocked. Switched from deprecated TestClient HTTPX fallback to ASGITransport. Ruff check and format verification passed for 13 Python files.
- Official Sarvam chat contract reviewed. Smoke script reported missing_key without making an HTTP request. Live verification was pending at that point.

Phase 3 awaits approval. Start with authorization boundaries, a small versioned stock and sales import, supplier evidence and reviewed document matches. Confirm units, returns and duplicate rules before calculating shortages.

## Phase 2 follow-up verification · 2026-12-25

- The ignored local key was configured. Used a one-command model override to select sarvam-105b. The configured conversations default remains unchanged.
- The first HTTP 200 response failed validation. A diagnostic call with reasoning enabled exhausted 768 completion tokens and returned null content (39 prompt, 807 total). The smoke script now explicitly disables reasoning for this short question, checks the returned model and tests for a pack-related question without printing the answer.
- Live HTTP 200 on the corrected request. Confirmed sarvam-105b, 471 ms client-observed latency, 43 prompt tokens, 56 completion tokens and 99 total. These counts describe the successful call only. Usage for the first failed validation was not captured. This is a narrow synthetic smoke check.
- Docker Engine 29.10.1 ran Compose PostgreSQL 18.4 with a fresh disposable volume. The service became healthy, reported its version and passed Alembic upgrade head and check. Removed the temporary container, network and volume.
- Default Pytest run passed 21 with one intentional skip. With RUN_POSTGRES_TESTS=1 all 22 passed in 1.42 seconds. Provider tests use mocks. Ruff check and format --check passed for 13 files.
- Pre-publication review covered 34 tracked files, local secret comparisons, historical objects and commit metadata. Offline Gitleaks 8.30.1 found no leaks. Normal Git author attribution is retained. Scanning cannot guarantee absence of every sensitive identifier.

Phase 2 verification complete. Phase 3, UI work and event submission remain out of scope.

## Phase 3 · Inventory, suppliers and document intelligence

- Added four reversible revisions ending at 30e4f12197f8. Verified the complete downgrade and upgrade cycle and Alembic metadata check on isolated Docker PostgreSQL 18.4. No changes to the dependency lockfile. No existing user database was used.
- Access, inventory, supplier and document milestones passed 23, 24, 25 and 30 tests respectively. Final default run passed 28 and skipped eight PostgreSQL cases. The full suite passed 36 in 2.14 seconds. Ruff lint and format checks passed for 28 Python files.
- The synthetic seeder created six SKUs across five categories, 42 daily sales rows, three suppliers and three quotations with six lines. Includes Telugu and Hindi aliases, expired and ambiguous offers and two separately rendered synthetic PDFs. Seed dates roll with the local server day.
- R25 recorded 70,000 g sold over seven days. Physical 40,000 minus reserved 10,000 plus inbound 20,000 gives 50,000 g projected. Demand plus safety gives 80,000 g and a 30,000 g gap. Two valid offers at ₹50 and ₹51.50 per kg precede the expired ₹44 offer. This is a base-price comparison.
- One genuine Sarvam Document AI submission of the synthetic SYN-101 PDF returned 201 in 440 ms. Status and results returned 200 in 148 and 137 ms respectively, excluding the polling delay. The seller, reference, two descriptions and two prices matched. Annotations were present. No credit consumption metric or general accuracy is claimed. Separate mocked API tests verified correction, cross-organization denial and inert handling of hostile text.
- Remaining risks include operator recovery for interrupted jobs, review of commercial assumptions and production access, retention and upload hardening. Phase 4 requires approval before implementing landed costs, deterministic planning and scenarios.

## Phase 4 · Deterministic optimization and simulation

Published the five approved Phase 3 commits through be8889d. The public main SHA matched via anonymous GitHub API. Phase 4 checkpoints remain local.

- Introduced inr-cash-v1, exact bounded search, independent validation, versioned proposals and historical simulations. The [API guide](API_SPEC.md) documents nine authenticated operations. No new runtime dependencies or lockfile changes.
- Verified the reversible e85cd97d4239 migration on disposable Docker PostgreSQL 18.4. Metadata check passed. The final full run passed 70 tests in 3.29 seconds. Default run passed 56 with 14 database tests skipped. Ruff checked 38 Python files.
- Independent exhaustive enumeration matched all 80 seeded cases. Of 55 optimal positive allocations, all 55 passed validation and stayed on budget, with 17 complete and 38 partial. The remaining 25 were infeasible. Controlled time and node limits returned unknown or feasible without claiming optimality. A tampered quantity was rejected before any plan item could persist.
- The two synthetic budget fixtures reproduced identical selections in 200 runs per platform. macOS ARM64 Python 3.13.1 median 83 µs, p95 93 µs. Linux aarch64 Docker Python 3.13.18 median 85 µs, p95 97 µs. Tiny search times only. Larger requests can exhaust limits.
- Synthetic rice case, 30 kg gap and ₹3,000 budget. Five 10 kg packs from Coastal cost ₹2,923.75, leaving ₹76.25. Blocking Coastal increased cost by ₹51.25. One paisa below the cheapest valid basket was infeasible. Disallowing surplus also prevented purchase. Nine stored scenario fixtures plus multi-product priority and full-coverage cases passed. Rice and dal shared one ₹350 freight charge at ₹4,943.75 total. No inventory, source quote or baseline changes in simulations.
- Future work includes larger-basket evaluation, commercial policy review, production limits and reservation timing. Phase 5 awaits approval. No execution paths were added.

## Phase 5 verification

Phase 4 was published after review. All 13 commits through 0722646 matched the public repository. Phase 5 remains local. The agent is opt-in. No approval, purchase execution or UI was added.

### Automated checks

Docker Engine 29.10.1 ran a healthy isolated Compose PostgreSQL 18.4 service. Locked uv sync, e23a0c486acf downgrade to e85cd97d4239 and upgrade, metadata check, Ruff lint and format checks passed. Python 3.13.1 ran the backend locally. PostgreSQL mode passed 105 tests in 5.92 s. Default mode passed 79 with 26 conditional skips in 1.95 s. Provider traffic was simulated in pytest. Guardrails include viewer write denial, five foreign-organization reads returning 404, prompt injection, invalid arguments and unauthorized execution attempts. A forced interruption recovered with one proposal. A changed financial claim fell back to verified text.

The local Gitleaks scan of Git history and staged changes reported no leaks. A separate comparison found no configured credential matches in tracked content or history. No audio or local environment file was staged. These checks cannot certify the absence of all confidential information.

### Genuine Sarvam evaluation with synthetic data

Development runs exposed malformed slots, invented quantity, incorrect language, SKU/supplier confusion and overly broad commercial clarification. One corrected run completed all ten cases, then a repeat completed nine when Tamil failed closed. Added a single bounded fresh extraction for invalid dated INR requests. Its recovery branch passed with mock responses. The final scored run needed no second extraction. These small, repeated prompts measure behavior on the fixtures alone.

- Final ten cases matched 10/10 actions, 10/10 tool sequences and 10/10 expected outcomes including one correct missing-budget clarification. All five localized plans captured R25, INR 3,000 and 2027-01-15. All five validated as optimal at ₹2,923.75 with ₹76.25 remaining. All five explanations passed exact sentence verification. Mixed Telugu-English returned three offers, stock returned one record, shortages returned six and the ₹2,500 scenario correctly returned infeasible. The source plan remained unchanged.
- sarvam-105b final batch, client elapsed times. Intent median 520 ms, range 354–748 ms, 5,231 prompt and 505 completion tokens. Explanation median 570 ms, range 481–698 ms, 684 prompt and 416 completion tokens. Combined 6,836 tokens for these 15 calls only. Earlier diagnostics and other services are excluded.
- A separate voice turn on synthetic English rice audio detected ambiguity. After the first follow-up failed extraction, a literal SKU resolver was added. Repeat Saaras 725 ms, intent 394 ms and 521 tokens. The follow-up returned 40,000 g for R25 without further model use.
- Mayura v1 translated one generic product clarification into Telugu in 664 ms. Prism classified one rice price request as comparison in 152 ms with 73 input tokens. Both returned HTTP 200. No reliable classification quality estimate from one sample. Prism adds a call without resolving procurement parameters, so it stays outside routing.

| Synthetic language | Bulbul short ms | Saaras ms | Exact transcript | Bulbul proposal ms | Proposal WAV seconds |
| --- | ---: | ---: | --- | ---: | ---: |
| English | 534 | 277 | Yes | 1930 | 24.10 |
| Telugu | 521 | 341 | Yes | 2649 | 28.34 |
| Hindi | 440 | 311 | Yes | 2930 | 24.32 |
| Tamil | 459 | 303 | Minor spelling difference | 3410 | 26.74 |
| Kannada | 449 | 389 | Yes | 3290 | 28.10 |
| Telugu-English | 468 | 315 | Yes | — | — |

Saaras v4 detected the expected language in all six round trips. Bulbul v4-flash generated six short samples and five validated proposal WAVs in separate checks. Authenticated generation and retrieval succeeded in all five languages. Text review covered script, amounts and review caveats. No human listening panel, native-speaker fluency assessment, real accents, noisy audio or production latency evaluation. WAV files stay outside Git.

Next, seek separate Phase 6 approval for human decisions bound to immutable proposal versions, freshness checks, transactional idempotent orders and concurrency and audit tests.

## Phase 6 verification

Published the three approved Phase 5 commits through a5036fb after confidentiality checks. Git fetch returned zero divergence. Anonymous Git access verified the same public main hash. Phase 6 remains local.

- Implemented reviews, owner decisions, immutable approval evidence, freshness checks, internal orders, incoming commitments, cancellation, receipts, audit events and three read-only agent capabilities. No dependency change.
- Docker Engine 29.10.1 with isolated PostgreSQL 18.4 passed upgrade, downgrade and re-upgrade of 3dfd6f754045. Alembic found no drift. Locked sync, Ruff lint and formatting across 56 Python files passed. Default suite passed 87 with 43 conditional skips in 2.07 seconds. PostgreSQL suite passed all 130 in 9.76 seconds using simulated provider responses.
- PostgreSQL tests passed for simultaneous approval and execution, conflicting proposals, excess and concurrent receipts, supplier splitting, release on cancellation, cross-organization denial, modified inputs, expiry and append-only decision enforcement. A forced interruption after flushing commitments rolled back the order and inventory. Same-key retry succeeded once.
- Separate genuine sarvam-105b Telugu workflow passed in 6.34 seconds. Intent took 2,132 ms and 645 tokens. Explanation took 2,997 ms and 224 tokens. No retries. The test verified three offers, a 30 kg shortage, an independently validated ₹2,923.75 proposal, separate synthetic owner approval and internal issuance, a 50 kg commitment, zero remaining shortage, full receipt and eight audit events. On hand rose from 40 to 90 kg. Three execution prompts were blocked. This single controlled run used a synthetic owner test driver and no supplier communication.
- Next proposed milestone is Phase 7 integration, security and evaluation. Prioritize production identity, inventory reconciliation, multi-tenant load tests, recovery drills and broader multilingual checks. Await approval.

Final security checks found zero configured credential matches in history and 83 tracked files. Gitleaks reported no leaks in history and staged content. Local Markdown link checks passed. Scanning cannot exclude every confidential value.

## Phase 7 verification

After a confidentiality scan of 83 tracked files and Git history, published the four approved Phase 6 commits through 3e39b3e. Fresh fetch showed zero divergence across 20 commits. Anonymous Git returned the same main hash. Phase 7 was initially held locally for review.

- Locked offline dependency sync, Ruff lint and format checks passed on 60 Python files. Default suite passed 89 with 54 database skips in 2.34 s. The isolated Docker PostgreSQL 18.4 run passed 143 in 12.20 s. Revision rollback failed readiness as expected. Upgrade and Alembic metadata check passed.
- A fresh transactional restore matched all public table rows and sequence values. The restored database passed schema comparison and four follow-up checks in 1.48 s. This is a local synthetic drill.
- The PRD fixture selected supplier B at ₹880 under ₹900, leaving ₹20. The ₹850 simulation covered eight units from A at ₹820. Rejection created no order. Regeneration, approval and repeated execution produced one issuance.
- Reconciliation detected all five introduced counter changes. Protected API contract checks covered 57 operations. Four organizations reused one key across 32 concurrent request pairs. Same-tenant retries converged on four conversations and four cross-tenant reads returned 404. Two local samples gave p50/p95 of 21/45 ms and 23/81 ms. No production performance inference.
- Five mocked language workflows discarded corrupted explanations and preserved ₹2,923.75 and ₹76.25. Disabled agent and simulated timeout left manual planning available. No live provider calls were requested for this phase.
- Phase 8 requires explicit approval of the proposed UI/UX direction before frontend implementation. No UI work has begun.

Final checks covered 87 tracked files and reachable Git history. No configured credential matches or Gitleaks findings. Local Markdown links passed.

## Backend readiness verification

**Publication.** Reviewed 87 tracked files and reachable history before pushing only Phase 7 commits f351203, 94ec61d and 9cdeb09. A fresh fetch matched all 23 commits with zero divergence. A second anonymous Git lookup returned [9cdeb0923f9e439ec328661d60610f586cd31cc6](https://github.com/yemcharlapavankalyan/ProcureAI/commit/9cdeb0923f9e439ec328661d60610f586cd31cc6). The later readiness commits remain local on top of this history.

**Implementation.** Added time-limited credentials, audited owner recovery, atomic PostgreSQL quotas, attempt accounting, emergency switches and isolated synthetic judge organizations. The second pass serialized quota admission across minute boundaries and handled exhausted pools as unavailable. Added the [integration contract](FRONTEND_INTEGRATION.md), [runtime procedures](OPERATIONS.md), [hosting evaluation](DEPLOYMENT.md), [workflow](../.github/workflows/backend.yml) and [reproducible performance report](PERFORMANCE.md). Kept the dependency lock, solver, human authorization and internal-only purchase behavior.

**Evidence from local runs**

- Clean local clone with no .env or live key, locked offline install, Ruff lint and format passed on 67 Python files. Default tests passed 90 with 63 PostgreSQL-dependent skips. With isolated Docker PostgreSQL 18.4, all 153 tests passed in 23.89 seconds. Migration downgrade rejected readiness as expected. Re-upgrade to c78d8f7fcaf8, metadata checks and transactional restore passed. Public table data and sequence values matched. Four additional restored-database checks passed in 1.11 seconds.
- A route inventory test matched all 66 operations including two demo-only routes. Regression tests exercised session expiry, owner recovery, refusal after revocation, multi-instance limits, retry accounting, synthetic provider metadata, upload and extraction limits, demo isolation, five preset planning languages and human execution. No live provider traffic was needed or initiated.
- Local Docker build and loopback rehearsal verified two separate judge organizations, hidden production docs, blocked rotation and offline Telugu planning at 292,375 paise. During preparation Docker copy could not reliably read a tmpfs credential, and an internal-only network blocked the loopback endpoint. Private file capture and a second API network resolved these. A distinct runtime rehearsal verified UID 10001, a read-only root, readiness, missing judge routes, persistence across container recreation and loss of access for the replaced owner token. Disposable test projects and volumes were removed.
- All 280 benchmark requests returned expected responses. Single proposal median/p95 measured 27.11/31.38 ms. Four concurrent versions measured 66.04/92.27 ms. All 35 search results passed independent validation. All ten 16-product, 32-offer cases reached the time limit with feasible solutions and no optimality proof. Local measurements do not establish hosted capacity.
- actionlint 1.7.7 passed. Image indexes included Linux amd64 for the runner. Locked uv advisory audit reported no known vulnerabilities or adverse package status. Local credential matching, private-reference review and Gitleaks found no exposed secrets or confidential beta material. Manual review and automated checks cannot guarantee absence. GitHub-hosted CI, container OS vulnerability assessment and external deployment remain unverified.

**Stop for review.** No frontend, hosted identity, external judge access, provider purchase, domain, deployment or hackathon submission. Approval remains necessary for publishing these local changes, external access and costs, a production identity and data policy, optimizer changes or frontend work.
