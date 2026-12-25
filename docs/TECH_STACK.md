# Technology evaluation

**All choices are provisional.** Local CLI availability is recorded in [progress](PROGRESS.md). No compatibility matrix, dependency versions or vendor capabilities have been verified.

| Candidate | Intended use and trade-off | Evidence required before adoption |
| --- | --- | --- |
| Python, FastAPI, Pydantic | Typed HTTP inputs and small domain services. Framework models can leak into business rules. | Select a supported Python version, resolve dependencies in a clean environment and exercise validation and schema generation. |
| PostgreSQL, SQLAlchemy, Alembic | Transactions, constraints and schema history. Adds migration and connection management. | Choose a driver and sync or async strategy. Test migrations, rollback strategy, locking and concurrent writes on the target server. |
| OR-Tools or a simpler exact method | Integer allocation with supplier constraints. Native packages and solve latency may limit use. | Check target CPU and Python support, coefficient bounds and licensing. Compare tiny instances with exhaustive search. |
| Next.js, TypeScript, Tailwind CSS | Review screens and localized forms. Adds a separate build toolchain. | Verify Node compatibility, production build, keyboard navigation, script rendering and mobile layouts. |
| Sarvam AI APIs | Candidate for speech and language tasks. Introduces data transfer, cost and availability risks. | Confirm official contracts, languages, limits, pricing, retention and consent. Test approved synthetic samples only after authorization. |
| LangGraph | Possible stateful orchestration for branching interactions. A second source of workflow state risks inconsistency. | Demonstrate a need beyond application services. Prove resume cannot replay a purchase. |
| Pytest, Docker, GitHub Actions | Tests and repeatable builds. Containers and hosted CI add overhead. | Prove local tests first, then verify clean builds, supported architectures and minimal CI permissions before enabling hosted runs. |

Record versions, date, evidence and rationale in [decisions](DECISIONS.md) when selecting each component. Lock resolved dependencies by ecosystem. Avoid installing future-phase libraries in the initial backend.
