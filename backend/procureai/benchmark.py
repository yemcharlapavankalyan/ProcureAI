"""Local synthetic ASGI + PostgreSQL workload. Requires an isolated test database."""

import asyncio
import math
import platform
import resource
import secrets
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from time import monotonic, process_time

import httpx
from sqlalchemy import event

from .access import bootstrap
from .commercial import Offer
from .config import load_settings
from .demo import populate
from .main import create_app
from .optimizer import Need, Problem, solve
from .validation import validate


def summarize(name, times, errors):
    p95 = sorted(times)[math.ceil(len(times) * 0.95) - 1]
    print(
        name,
        len(times),
        "median_ms",
        round(statistics.median(times), 2),
        "p95_ms",
        round(p95, 2),
        "errors",
        errors,
        "error_pct",
        round(100 * errors / len(times), 2),
        flush=True,
    )


def stress(size, trials):
    needs = [Need(1, i, "piece", 10, 2) for i in range(1, size + 1)]
    offers = [
        Offer(
            1,
            i,
            i,
            i,
            (i + 1) // 2,
            1,
            "piece",
            100 + i,
            12,
            1,
            1,
            "2026-02-01",
            "2026-03-01",
            0,
            0,
            False,
            20,
            0,
            0,
            "synthetic",
        )
        for i in range(1, 2 * size + 1)
    ]
    p = Problem(1, needs, offers, "2026-02-01", "2026-02-10", size * 1500)
    outcomes = Counter()
    times = []
    errors = 0
    nodes = []
    for _ in range(trials):
        start = monotonic()
        result = solve(p)
        times.append(1000 * (monotonic() - start))
        nodes.append(result["visited"])
        outcomes[(result["status"], result["stop"])] += 1
        errors += int(not validate(p, result)["valid"])
    summarize(f"solver-{size}-{2 * size}", times, errors)
    print("status_stop", dict(outcomes), "nodes", min(nodes), max(nodes), flush=True)
    return errors


async def benchmark():
    config = load_settings()
    if config.app_env != "test" or config.demo_mode or not config.postgres_password:
        raise SystemExit("Use a migrated, disposable test database")
    app = create_app(
        config.model_copy(
            update={
                "agent_enabled": False,
                "document_ai_enabled": False,
                "providers_disabled": True,
                "log_level": "ERROR",
            }
        )
    )
    timings = defaultdict(list)
    errors = Counter()
    peaks = Counter()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://synthetic"
        ) as client,
    ):
        for name in ["db", "control"]:
            pool = getattr(app.state, name).engine.pool

            def observe(*_, pool=pool, name=name):
                peaks[name] = max(peaks[name], pool.checkedout())

            event.listen(pool, "checkout", observe)

        async def measure(label, method, path, token, body=None, expected=200):
            headers = {
                "Authorization": "Bearer " + token,
                "Idempotency-Key": secrets.token_hex(12),
            }
            start = monotonic()
            r = await client.request(
                method, "/api/v1" + path, headers=headers, json=body
            )
            timings[label].append(1000 * (monotonic() - start))
            if r.status_code != expected:
                errors[label] += 1
                return {}
            return r.json()

        tenants = []
        for _ in range(20):
            with app.state.db.sessions.begin() as db:
                _, token = bootstrap(
                    db, "Synthetic benchmark " + secrets.token_hex(10), "owner"
                )
            client.headers["Authorization"] = "Bearer " + token
            await populate(client)
            product = (
                (await client.get("/api/v1/inventory?q=R25"))
                .raise_for_status()
                .json()[0]["id"]
            )
            params = {
                "budget_paise": 300000,
                "product_ids": [product],
                "deadline": str(date.today() + timedelta(days=7)),
            }
            request = (
                (
                    await client.post(
                        "/api/v1/procurement-requests",
                        json=params,
                        headers={"Idempotency-Key": "synthetic-request"},
                    )
                )
                .raise_for_status()
                .json()
            )
            tenants.append(
                (token, product, f"/procurement-requests/{request['id']}/plans")
            )
        del client.headers["Authorization"]
        start, cpu = monotonic(), process_time()
        for i, (token, product, path) in enumerate(tenants):
            for label, url in [
                ("inventory", "/inventory"),
                ("comparison", f"/inventory/{product}/comparison"),
                ("shortages", "/shortages"),
            ]:
                await measure(label, "GET", url, token)
            await measure(
                "isolation",
                "GET",
                f"/inventory/{product}",
                tenants[i - 1][0],
                expected=404,
            )
            await measure("generate", "POST", path, token)
            plans = await asyncio.gather(
                *(measure("parallel_same_org", "POST", path, token) for _ in range(4))
            )
            current = max(plans, key=lambda p: p["version"])
            assert current["result"]["validation"]["remaining"] == 7625
            review = await measure(
                "submit",
                "POST",
                f"/plans/{current['id']}/submit",
                token,
                {"version": current["version"]},
            )
            url = f"/approvals/{review['id']}"
            await measure("approve", "POST", url + "/approve", token, {})
            issued = await measure("execute", "POST", url + "/execute", token)
            assert len(issued["orders"]) == 1
            report = await measure("reconcile", "GET", "/reconciliation", token)
            assert report["consistent"]
        for i in range(0, 20, 5):
            await asyncio.gather(
                *(
                    measure("parallel_tenants", "POST", path, token)
                    for token, _, path in tenants[i : i + 5]
                )
            )
        for name, times in timings.items():
            summarize(name, times, errors[name])
        print(
            "API seconds",
            round(monotonic() - start, 2),
            "CPU seconds",
            round(process_time() - cpu, 2),
            "peak pool checkouts",
            dict(peaks),
            "after",
            [getattr(app.state, n).engine.pool.checkedout() for n in ("db", "control")],
        )
    cpu = process_time()
    invalid = sum(stress(size, n) for size, n in [(1, 20), (8, 5), (16, 10)])
    scale = 1024**2 if sys.platform == "darwin" else 1024
    print(
        platform.system(),
        platform.machine(),
        platform.python_version(),
        "solver CPU seconds",
        round(process_time() - cpu, 2),
        "process peak MiB",
        round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale, 2),
    )
    if invalid or sum(errors.values()):
        raise SystemExit("Unexpected results")


if __name__ == "__main__":
    asyncio.run(benchmark())
