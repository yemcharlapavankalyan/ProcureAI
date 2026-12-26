# ProcureAI

ProcureAI is a multilingual procurement backend for Indian small and medium-sized businesses. An owner can ask what to reorder, compare supplier terms, review a plan within budget and authorize internal orders.

**Backend readiness · local verification complete.** Phase 7 is published. The subsequent backend changes add expiring credentials, cross-instance resource controls, owner usage reports and a provider-free judge rehearsal. The frontend and external hosting remain deferred. See the [66-operation integration guide](docs/FRONTEND_INTEGRATION.md), [operations](docs/OPERATIONS.md), [deployment options](docs/DEPLOYMENT.md) and [performance measurements](docs/PERFORMANCE.md).

With Docker running, from `backend/` run `uv run --locked python scripts/judges.py --verify` for two disposable synthetic sessions. Omit `--verify` for a supervised local demo. This uses separate temporary data and fixed multilingual prompts. Keep development credentials private. For a persistent local runtime see [startup](docs/OPERATIONS.md#start-and-check).

Local verification passed 153 PostgreSQL tests plus four checks on a restored database, Ruff lint and formatting, workflow syntax, dependency advisory and secret scans. The hosted workflow awaits publication. See the [verification record](docs/PROGRESS.md#backend-readiness-verification).

**Phase 7 · Backend integration, security and evaluation.** Owners can [reconcile inventory and supplier counters](docs/API_SPEC.md#phase-7-operations). For a reproducible [synthetic backend check](docs/TESTING.md#phase-7-backend-check), run `cd backend` followed by `uv run --locked python scripts/verify_backend.py` with Docker running. This creates and removes an isolated Compose project. See the [verification record](docs/PROGRESS.md#phase-7-verification).

**Phase 6 · Human approval and internal purchase orders.** Editors and owners can submit validated proposals. Only owners can approve, reject, issue, cancel and receive orders. The assistant can explain status. No supplier dispatch, payments or frontend are included.

After migrating the database, follow the [human procurement API](docs/API_SPEC.md#phase-6-human-procurement). Review the exact version and full commercial evidence before issuing. Orders add incoming commitments. Record actual deliveries in normalized units. Imported incoming stock must exclude these orders. See [accounting rules](docs/DATABASE.md#phase-6-accounting) and [verification](docs/PROGRESS.md#phase-6-verification).

The agent is opt-in. After database setup, configure AGENT_ENABLED=true and SARVAM_API_KEY in the ignored local .env only with permission to send instructions and audio to Sarvam. Restart the server. The core inventory and planning endpoints work independently. See the [agent API](docs/API_SPEC.md#phase-5-agent), [workflow](docs/AI_WORKFLOW.md) and [measured results](docs/PROGRESS.md#phase-5-verification).

## Run locally

Use Python 3.13 and uv. For the optional database service use Docker with Compose. Run from the repository root.

```sh
umask 077
cp -n .env.example .env
cd backend
uv sync --locked
uv run --locked uvicorn procureai.main:create_app --factory --host 127.0.0.1 --no-access-log
```

Visit [Swagger UI](http://127.0.0.1:8000/docs), [OpenAPI](http://127.0.0.1:8000/openapi.json) or [API information](http://127.0.0.1:8000/api/v1/info). Liveness at `/health/live` works without credentials. Expect 503 from `/health/ready` until PostgreSQL is reachable and migrated to the application's Alembic head. Restart after editing settings.

## Database and migrations

Set a unique POSTGRES_PASSWORD in the ignored root .env before starting the service. Keep it private. Compose binds to loopback port 55432 by default. Alternatively set the POSTGRES_* values for a dedicated existing local database. Run from the repository root.

```sh
docker compose config -q
docker compose up -d --wait db
cd backend
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
```

Apply all migrations through c78d8f7fcaf8 before using business routes. After adding mapped models, import them in migrations/env.py, run `uv run --locked alembic revision --autogenerate -m "describe change"` and review both directions. Test `uv run --locked alembic downgrade -1` only after applying a reversible revision on a disposable database. From the root, `docker compose down` retains the database volume. Changing the password in .env does not rotate an initialized database.

## Verify from backend/

```sh
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
# Apply formatting when editing
uv run --locked ruff format .
# Only with a dedicated test database
RUN_POSTGRES_TESTS=1 uv run --locked pytest -q
```

Tests mock all provider traffic. For a separate live check set SARVAM_API_KEY privately in the root .env. Run `SARVAM_MODEL=sarvam-105b uv run --locked python -m procureai.smoke` from backend/. This sends one fixed synthetic prompt, may consume account quota and logs only the validated model, operational metadata and available token counts. Never paste credentials into chat, terminal commands or commits. See [verification results](docs/PROGRESS.md).

## Try the Phase 3 workflow

After running migrations, start the local API and run one of these commands from backend/ against a dedicated development database.

```sh
# Create the synthetic wholesaler with stock, sales and competing quotes
uv run --locked python -m procureai.demo
# Or create a separate empty organization
uv run --locked python -m procureai.access "Example Business" owner
```

Use a new organization name for each bootstrap. The demo uses a fixed name, so seed it once. Each command writes a random owner credential to a new mode 0600 file under the ignored secrets/ directory. Import it into your password manager. The default absolute lifetime is seven days and the idle limit is 12 hours. See [rotation, revocation and recovery](docs/OPERATIONS.md#credentials). In local Swagger UI use Authorize and enter the token privately. Never commit credentials or paste them into requests as query parameters.

1. Read /api/v1/me and /api/v1/inventory. Find R25 in the [synthetic catalog](backend/tests/fixtures/synthetic/inventory.csv).
2. Inspect /api/v1/shortages. With the default window on seed day the rice shortage is 30,000 g.
3. Use the product ID at /api/v1/inventory/{product_id}/comparison. Two eligible packs cost ₹50 and ₹51.50 per kg before charges. Review expired and incomplete alternatives at /api/v1/recommendations.
4. Try the [first](backend/tests/fixtures/synthetic/SYN-101.pdf) or [second](backend/tests/fixtures/synthetic/SYN-202.pdf) synthetic PDF in the [review workflow](docs/API_SPEC.md). The seed uses rolling dates, independent of the fixed PDF dates. Use a fresh organization for manual PDF entry to avoid duplicate quote references.

Document AI is opt-in. Only enable DOCUMENT_AI_ENABLED for approved documents. A separate live verification command, `uv run --locked python -m procureai.document_smoke`, sends the fixed SYN-101 PDF to Sarvam using available account quota regardless of the HTTP feature flag. Do not use customer documents for testing.

Phase 3 verification passed all 36 PostgreSQL-enabled tests. The live Document AI check matched the supplier, quote reference, both descriptions and both prices, and returned source annotations. [Verification details](docs/PROGRESS.md)

## Plan with the synthetic grocery dataset

Use a fresh development seed. Phase 3 quotes lack explicit tax treatment, handling and minimum order amounts. They remain readable but cannot be planned until complete quotes are recorded. See [commercial assumptions](docs/COMMERCIAL.md) and [planning endpoints](docs/API_SPEC.md).

1. In Swagger, create a procurement request for the seeded R25 product ID, budget_paise 300000 and a deadline five days from today. Use a fresh Idempotency-Key for each new operation and reuse it only for retries.
2. Generate a plan for that request. The 30 kg gap requires 50 kg to meet either supplier minimum. Five 10 kg packs at ₹515 plus ₹128.75 GST and ₹220 freight total ₹2,923.75. That leaves ₹76.25. The 20 kg surplus is shown separately.
3. Simulate blocking the selected supplier. Two 25 kg packs from the other supplier cost ₹2,975, an increase of ₹51.25. Set excess_pct to 0 instead and neither minimum fits.
4. To reproduce the small deterministic benchmark without database or provider traffic run `uv run --locked python -m procureai.evaluate` from backend/.

## Phase 2 verification

A genuine Sarvam 105B request for a synthetic rice purchase passed the model and pack-size question checks in 471 ms (43 prompt tokens, 56 completion tokens). This single observation does not measure general accuracy or typical latency. The smoke request disables reasoning to keep the short answer within its output limit.

Docker Compose PostgreSQL 18.4 passed migrations and the integration suite. All 22 tests passed with mocked provider traffic. Ruff lint and formatting checks passed. See [the verification log](docs/PROGRESS.md) for scope and limitations.

## A purchase from start to finish

An owner imports stock and sales, uploads quotes and gives instructions by text or voice. ProcureAI asks about ambiguous quantities and terms. Deterministic calculations produce an itemized recommendation showing costs, uncovered demand and alternatives. The owner can reject it or approve that exact version. A separate action records purchase orders and their history. External dispatch is outside the proposed MVP.

## Project guide

| Question | Start here |
| --- | --- |
| Who uses it and what counts as success? | [Product requirements](docs/PRD.md) · [Hackathon plan](docs/HACKATHON.md) |
| Where does each responsibility belong? | [Architecture](docs/ARCHITECTURE.md) · [Technology evaluation](docs/TECH_STACK.md) |
| How will records and requests work? | [Database](docs/DATABASE.md) · [HTTP API](docs/API_SPEC.md) |
| What can AI do safely? | [AI workflow](docs/AI_WORKFLOW.md) · [Security](docs/SECURITY.md) |
| How will we verify the product? | [Testing](docs/TESTING.md) |
| What is approved and what comes next? | [Decisions](docs/DECISIONS.md) · [Roadmap](docs/ROADMAP.md) · [Progress](docs/PROGRESS.md) |

Read [AGENTS.md](AGENTS.md) before making changes. The [environment template](.env.example) documents server settings. Keep private data and local configuration out of Git.

The target includes a portfolio demonstration and a possible Sarvam AI Year-End Hackathon submission. Eligibility and integration details remain unverified.

## Phase 5 verification

Docker PostgreSQL 18.4 passed the reversible migration and all 105 automated tests with simulated providers. The final genuine Sarvam run matched 10/10 synthetic tasks, including a clarification and an infeasible scenario. An earlier repeat scored 9/10. Five languages produced the same validated ₹2,923.75 proposal and private WAV summaries. See [measurements and limitations](docs/PROGRESS.md#phase-5-verification).
