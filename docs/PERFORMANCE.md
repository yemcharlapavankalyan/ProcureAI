# Local synthetic performance baseline

These are local observations on Darwin arm64, Python 3.13.1, PostgreSQL 18.4 in Docker. HTTPX used the FastAPI ASGI transport in process with real SQL transactions and shared rate controls. Network ingress, TLS, Uvicorn worker scheduling, provider latency and remote database round trips are excluded. No production throughput, availability target or customer traffic is implied.

## Reproduce

Use an unused loopback port and a **new disposable** project on a POSIX host. These commands create synthetic organizations and internal orders. The benchmark refuses non-test mode. Never use a customer or development database. From the repository root in a fresh shell with Docker and uv available, run the following. The subshell cleans up its own random project.

```sh
(
  set -e
  export APP_ENV=test POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=55488
  export POSTGRES_DB=procureai POSTGRES_USER=procureai
  export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
  export COMPOSE_PROJECT_NAME="procureai-benchmark-$(openssl rand -hex 6)"
  export AGENT_ENABLED=false DOCUMENT_AI_ENABLED=false PROVIDERS_DISABLED=true DEMO_MODE=false
  export LIMITS='{}' POSTGRES_POOL_SIZE=8
  trap 'docker compose --env-file /dev/null -f compose.yaml down --volumes' EXIT
  docker compose --env-file /dev/null -f compose.yaml up -d --wait db
  (cd backend && uv run --locked alembic upgrade head && uv run --locked python -m procureai.benchmark)
)
```

The [workload](../backend/procureai/benchmark.py) seeds 20 isolated grocery businesses with six products, 42 daily sales rows and three supplier quotations each. It uses a 300,000 paise budget for R25. Setup is excluded from API timing. It checks the remaining 7,625 paise, one internal order and clean reconciliation. Summary latency uses the median and nearest-rank p95 of individual calls. Errors count unexpected HTTP statuses. Each isolation check must return 404 for a foreign product.

| Operation | Calls | Median ms | p95 ms | Errors |
| --- | ---: | ---: | ---: | ---: |
| Inventory | 20 | 11.61 | 16.59 | 0 |
| Supplier comparison | 20 | 11.88 | 23.59 | 0 |
| Shortages | 20 | 12.06 | 14.59 | 0 |
| Foreign product denial | 20 | 10.80 | 14.72 | 0 |
| Fresh proposal | 20 | 27.11 | 31.38 | 0 |
| Four concurrent versions per organization | 80 | 66.04 | 92.27 | 0 |
| Submit | 20 | 25.86 | 43.11 | 0 |
| Approve | 20 | 25.55 | 31.80 | 0 |
| Execute | 20 | 29.14 | 39.50 | 0 |
| Reconcile | 20 | 15.05 | 18.22 | 0 |
| Five concurrent organizations after issue | 20 | 95.81 | 138.64 | 0 |

All 280 measured requests returned the expected status (0% errors). The API loop took 5.67 s wall time and 2.90 s process CPU. The last group has incoming commitments and no remaining demand. Its timing includes contention, and the work differs from fresh generation. Business and control pools each peaked at five checked-out connections and both ended at zero. The control pool reached its configured ceiling. Peak process RSS was 131.95 MiB including setup and solver runs. PostgreSQL and container overhead are excluded. Pool peaks do not measure queue wait time or prove adequate capacity.

## Solver behavior

Each synthetic product requires ten pieces with two alternative offers. Each trial uses the existing 50,000-node and 1,000 ms search bounds. Latencies cover solve only. The independent validator checked every returned candidate after timing.

| Products / offers | Runs | Median ms | p95 ms | Visited nodes | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 / 2 | 20 | 0.92 | 1.57 | 121 | 20 optimal |
| 8 / 16 | 5 | 864.68 | 889.15 | 50,000 | 5 feasible, node limit |
| 16 / 32 | 10 | 1,000.35 | 1,001.82 | 5,608–6,685 | 10 feasible, time limit |

All 35 passed validation. Solver workload CPU including validation was 13.94 s. The search checks time periodically and finishing a result adds overhead. Feasibility does not establish optimality or quantify the gap. No maximum-size trial proved optimal. A limited search without a candidate must remain inconclusive unless infeasibility is proved.

The main scaling concerns are CPU-bound combinatorial search, organization-level write serialization, control connection contention and reconciliation scans as ledgers grow. Keep the existing solver and explicit status. Before increasing limits or replicas, measure sustained mixed traffic, queue wait, larger ledgers and simultaneous near-limit searches on the proposed host. Compare separately approved optimization alternatives against the same instances and small exhaustive reference cases. The sample is too small for tail guarantees.
