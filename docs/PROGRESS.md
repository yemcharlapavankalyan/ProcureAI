# Project progress

**Current milestone** — Phase 4 complete. Phase 5 awaits approval.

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
