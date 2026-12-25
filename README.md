# ProcureAI

ProcureAI is a planned multilingual procurement assistant for Indian small and medium-sized businesses. An owner should be able to ask what to reorder, compare supplier terms, review a plan within budget and approve specific purchases.

**Phase 2 · Local backend foundation.** Health checks, API metadata, PostgreSQL infrastructure and a private Sarvam chat adapter are implemented. The procurement workflow below is the target. No frontend or procurement transactions exist.

## Run locally

Use Python 3.13 and uv. For the optional database service use Docker with Compose. Run from the repository root.

```sh
umask 077
cp -n .env.example .env
cd backend
uv sync --locked
uv run --locked uvicorn procureai.main:create_app --factory --host 127.0.0.1 --no-access-log
```

Visit [Swagger UI](http://127.0.0.1:8000/docs), [OpenAPI](http://127.0.0.1:8000/openapi.json) or [API information](http://127.0.0.1:8000/api/v1/info). Liveness at `/health/live` works without credentials. Expect 503 from `/health/ready` until PostgreSQL is configured and reachable. Restart after editing settings.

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

No application revisions exist yet. After adding mapped models, import them in migrations/env.py, run `uv run --locked alembic revision --autogenerate -m "describe change"` and review both directions. Test `uv run --locked alembic downgrade -1` only after applying a reversible revision on a disposable database. From the root, `docker compose down` retains the database volume. Changing the password in .env does not rotate an initialized database.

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
