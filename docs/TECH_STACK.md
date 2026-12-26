# Technology evaluation

**Phase 2 selection** — Python 3.13.1 with uv 0.13.0. The [lockfile](../backend/uv.lock) pins the environment tested on macOS ARM64. Recheck platform support before deployment.

| Area | Verified installed versions |
| --- | --- |
| HTTP | FastAPI 0.168.4, Uvicorn 0.58.0, HTTPX 0.29.0 |
| Validation | Pydantic 2.14.4, Pydantic Settings 2.16.4 |
| Storage | PostgreSQL 18.4, SQLAlchemy 2.1.10, psycopg binary 3.3.11, Alembic 1.20.1 |
| Quality | Pytest 9.2.0, Ruff 0.17.8 |

## Evaluation criteria

The original evaluation below also covers future dependencies. See [progress](PROGRESS.md) for verification limits.

| Candidate | Intended use and trade-off | Evidence required before adoption |
| --- | --- | --- |
| Python, FastAPI, Pydantic | Typed HTTP inputs and small domain services. Framework models can leak into business rules. | Select a supported Python version, resolve dependencies in a clean environment and exercise validation and schema generation. |
| PostgreSQL, SQLAlchemy, Alembic | Transactions, constraints and schema history. Adds migration and connection management. | Choose a driver and sync or async strategy. Test migrations, rollback strategy, locking and concurrent writes on the target server. |
| OR-Tools or a simpler exact method | Integer allocation with supplier constraints. Native packages and solve latency may limit use. | Check target CPU and Python support, coefficient bounds and licensing. Compare tiny instances with exhaustive search. |
| Next.js, TypeScript, Tailwind CSS | Review screens and localized forms. Adds a separate build toolchain. | Verify Node compatibility, production build, keyboard navigation, script rendering and mobile layouts. |
| Sarvam AI APIs | Candidate for speech and language tasks. Introduces data transfer, cost and availability risks. | Confirm official contracts, languages, limits, pricing, retention and consent. Test approved synthetic samples only after authorization. |
| LangGraph | 1.3.6 locked on Python 3.13.1 for the Phase 5 bounded supervisor. PostgreSQL holds application checkpoints. | Failed proposal generation can resume with the same tool key. Purchase execution remains out of scope. |
| Pytest, Docker, GitHub Actions | Tests and repeatable builds. Containers and hosted CI add overhead. | Prove local tests first, then verify clean builds, supported architectures and minimal CI permissions before enabling hosted runs. |

Record versions, date, evidence and rationale in [decisions](DECISIONS.md) when selecting each component. Lock resolved dependencies by ecosystem. Avoid installing future-phase libraries in the initial backend.

## Backend readiness tools

No runtime package or lockfile change was required. PostgreSQL 18.4 supports the shared counters and transaction-scoped admission lock. The backend image uses a Python 3.13 slim build with pinned digest and uv 0.13.0, without development dependencies in the runtime environment. Development and verification require Docker Compose v2 with support for the judge overlay's !override tag. [CI configuration](../.github/workflows/backend.yml) is local until separately published.
