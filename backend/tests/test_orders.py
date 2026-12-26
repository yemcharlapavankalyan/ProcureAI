"""Synthetic wholesale approvals on real PostgreSQL."""

import asyncio
import os
from datetime import date, timedelta

import pytest
from test_proposals import generate, key
from test_proposals import seeded as seeded  # noqa: PLC0414
from test_workflow import auth

from procureai import lifecycle
from procureai.config import load_settings
from procureai.database import Database
from procureai.models import Line, Plan, Product, Quote, Review

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.getenv("RUN_POSTGRES_TESTS") != "1", reason="requires isolated PostgreSQL"
    ),
]
ROOT = "/api/v1"
A = ROOT + "/approvals"
P = ROOT + "/purchase-orders"


async def post(c, url, k, body=None, actor=None, status=200):
    r = await c.post(url, headers={**key(k), **(actor or {})}, json=body)
    assert r.status_code == status, (url, r.text)
    return r.json()


async def submit(c, plan, actor=None):
    url = ROOT + f"/plans/{plan['id']}/submit"
    return await post(
        c, url, "submit" + str(plan["id"]), {"version": plan["version"]}, actor
    )


async def ready(c, params):
    _, p = await generate(c, params)
    review = await submit(c, p)
    url = A + "/" + str(review["id"])
    await post(c, url + "/approve", "decision", {"comment": "Synthetic approval"})
    return url, p


async def rice(c):
    return next(
        row for row in (await c.get(ROOT + "/shortages")).json() if row["sku"] == "R25"
    )


async def test_issue_and_receive(seeded):
    c, other, params, item = seeded
    url, plan = await ready(c, params)
    result = await post(c, url + "/execute", "exec")
    assert result == await post(c, url + "/execute", "exec")
    assert result == await post(c, url + "/execute", "new-key")
    (order,) = result["orders"]
    assert order["bill"] == plan["result"]["bill"]["orders"][0]
    assert order["bill"]["landed"] == 292375
    assert order["version"] == plan["version"] and order["plan_id"] == plan["id"]
    path = P + "/" + str(order["id"])
    assert (await c.get(path, headers=other)).status_code == 404
    assert (
        await c.get(P, params={"supplier_id": order["supplier_id"], "status": "issued"})
    ).json() == [order]
    stock = await rice(c)
    assert (
        stock["committed"] == 50000
        and stock["shortage"] == 0
        and stock["available"] == 30000
    )
    line = order["lines"][0]["line_id"]

    def receipt(n):
        return {"lines": [{"line_id": line, "units": n}]}

    first = await post(c, path + "/receipts", "part", receipt(20000))
    assert first["status"] == "partial" and first["lines"][0]["outstanding"] == 30000
    assert first == await post(c, path + "/receipts", "part", receipt(20000))
    await post(c, path + "/receipts", "part", receipt(100), status=409)
    await post(c, path + "/cancel", "cancel", status=409)
    await post(c, path + "/receipts", "extra", receipt(30001), status=409)
    assert (await rice(c))["committed"] == 30000
    last = await post(c, path + "/receipts", "done", receipt(30000))
    assert last["status"] == "received"
    assert (await rice(c))["projected"] == stock["projected"]
    assert (await c.get(ROOT + "/inventory/" + str(item["id"]))).json()[
        "on_hand"
    ] == 90000
    events = (await c.get(ROOT + "/procurement-audit")).json()
    assert all(e["correlation"] for e in events)
    assert {
        "review.submitted",
        "review.approved",
        "order.issued",
        "execution.duplicate",
        "order.partial",
        "order.received",
        "commitment.changed",
    } <= {e["action"] for e in events}


async def test_roles_rejection(seeded):
    c, other, params, _ = seeded
    editor, viewer = [
        auth(
            (await c.post(ROOT + "/members", json={"name": r, "role": r})).json()[
                "token"
            ]
        )
        for r in ("editor", "viewer")
    ]
    _, p = await generate(c, params)
    path = ROOT + f"/plans/{p['id']}/submit"
    await post(c, path, "v", {"version": 1}, viewer, 403)
    review = await submit(c, p, editor)
    assert (await c.get(A + "?status=pending")).json() == [review]
    url = A + "/" + str(review["id"])
    await post(c, url + "/approve", "approve", {}, editor, 403)
    await post(c, url + "/execute", "execute", None, editor, 403)
    await post(c, url + "/approve", "other", {}, other, 404)
    await post(c, url + "/approve", "fake", {"actor": 1}, status=422)
    await post(c, url + "/reject", "reject", {"reason": " "}, status=422)
    result = await post(c, url + "/reject", "reject", {"reason": "Too much surplus"})
    assert result["decision"]["note"] == "Too much surplus"
    await post(c, url + "/approve", "late", {}, status=409)
    await post(c, url + "/execute", "exec", status=409)
    assert (await c.get(P)).json() == []
    assert any(
        e["action"] == "authorization.denied"
        for e in (await c.get(ROOT + "/procurement-audit")).json()
    )


async def test_races_cancel(seeded):
    c, _, params, _ = seeded
    _, p = await generate(c, params)
    review = await submit(c, p)
    url = A + "/" + str(review["id"])
    decisions = await asyncio.gather(
        *(c.post(url + "/approve", json={}, headers=key(i)) for i in range(2))
    )
    assert sorted(r.status_code for r in decisions) == [200, 409]
    pair = await asyncio.gather(
        *(post(c, url + "/execute", "execute" + str(i)) for i in range(2))
    )
    assert pair[0] == pair[1]
    (order,) = (await c.get(P)).json()
    path = P + "/" + str(order["id"])
    assert (await post(c, path + "/cancel", "cancel"))["status"] == "cancelled"
    assert (await rice(c))["shortage"] == 30000
    assert (await rice(c))["available"] == 30000
    await post(c, path + "/cancel", "again", status=409)
    assert (await post(c, url + "/execute", "replay"))["orders"][0][
        "status"
    ] == "cancelled"


async def test_competing_plans(seeded):
    c, _, params, _ = seeded
    url, _ = await ready(c, params)
    req = await post(c, ROOT + "/procurement-requests", "second", params)
    plan = await post(
        c, ROOT + f"/procurement-requests/{req['id']}/plans", "second-plan"
    )
    other = A + "/" + str((await submit(c, plan))["id"])
    await post(c, other + "/approve", "second-decision", {})
    pair = await asyncio.gather(
        *(
            c.post(path + "/execute", headers=key(path.split("/")[-1] + "-race"))
            for path in (url, other)
        )
    )
    assert sorted(r.status_code for r in pair) == [200, 409]
    assert sorted(r["status"] for r in (await c.get(A)).json()) == ["executed", "stale"]
    assert len((await c.get(P)).json()) == 1


async def test_interruption(seeded, monkeypatch):
    c, _, params, _ = seeded
    url, _ = await ready(c, params)
    original = lifecycle.adjust

    def fail(*args):
        original(*args)
        args[0].db.flush()
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(lifecycle, "adjust", fail)
    await post(c, url + "/execute", "retry", status=503)
    assert (await c.get(P)).json() == [] and (await rice(c))["shortage"] == 30000
    assert (await c.get(url)).json()["review"]["status"] == "approved"
    monkeypatch.setattr(lifecycle, "adjust", original)
    assert len((await post(c, url + "/execute", "retry"))["orders"]) == 1


@pytest.mark.parametrize(
    "change",
    ["price", "terms", "expiry", "available", "inventory", "version", "timeout"],
)
async def test_stale(seeded, change):
    c, _, params, _ = seeded
    url, p = await ready(c, params)
    choice = p["result"]["selection"][0]
    db = Database(load_settings())
    with db.sessions.begin() as session:
        q = session.get(Quote, choice["quote"])
        line = session.get(Line, choice["line"])
        if change == "price":
            line.price += 1
        if change == "terms":
            q.freight += 1
        if change == "expiry":
            q.valid_until = date.today() - timedelta(days=1)
        if change == "available":
            line.available = 1
        if change == "inventory":
            session.get(Product, choice["product"]).reserved += 1
        if change == "version":
            session.get(Plan, p["id"]).version += 1
        if change == "timeout":
            session.get(Review, int(url.split("/")[-1])).expires = (
                date.today() - timedelta(days=1)
            )
    db.engine.dispose()
    await post(c, url + "/execute", "exec", status=409)
    assert (await c.get(url)).json()["review"]["status"] == (
        "expired" if change == "timeout" else "stale"
    )
    assert (await c.get(P)).json() == []


async def test_split_orders(seeded):
    c, _, params, _ = seeded
    ids = {r["sku"]: r["id"] for r in (await c.get(ROOT + "/inventory")).json()}
    params.update(
        product_ids=[ids["O1"], ids["D5"]],
        budget_paise=1000000,
        net_requirements={str(ids["O1"]): 12000, str(ids["D5"]): 15000},
    )
    url, p = await ready(c, params)
    orders = (await post(c, url + "/execute", "split"))["orders"]
    assert len({r["supplier_id"] for r in orders}) == 2
    assert (
        sum(r["bill"]["landed"] for r in orders)
        == p["result"]["bill"]["totals"]["landed"]
    )


async def test_superseded_and_pending(seeded):
    c, _, params, _ = seeded
    path, p = await generate(c, params)
    review = await submit(c, p)
    new = await post(c, path, "new-version")
    assert new["version"] == 2
    url = A + "/" + str(review["id"])
    await post(c, url + "/approve", "old", {}, status=409)
    assert (await c.get(url)).json()["review"]["status"] == "stale"
    fresh = await submit(c, new)
    await post(c, A + f"/{fresh['id']}/execute", "pending", status=409)


async def test_receipt_race(seeded):
    c, _, params, _ = seeded
    url, _ = await ready(c, params)
    order = (await post(c, url + "/execute", "exec"))["orders"][0]
    path = P + f"/{order['id']}/receipts"
    body = {"lines": [{"line_id": order["lines"][0]["line_id"], "units": 30000}]}
    pair = await asyncio.gather(
        *(c.post(path, json=body, headers=key("receipt" + str(i))) for i in range(2))
    )
    assert sorted(r.status_code for r in pair) == [200, 409]
    assert (await rice(c))["committed"] == 20000


async def test_append_only_and_allocations(seeded):
    from sqlalchemy import update
    from sqlalchemy.exc import DBAPIError

    from procureai.models import Decision

    c, _, params, _ = seeded
    url, _p = await ready(c, params)
    db = Database(load_settings())
    with pytest.raises(DBAPIError, match="append only"), db.sessions.begin() as session:
        session.execute(
            update(Decision)
            .where(Decision.review_id == int(url.split("/")[-1]))
            .values(outcome="rejected", note="tamper")
        )
    order = (await post(c, url + "/execute", "issue"))["orders"][0]
    line = order["lines"][0]

    def remaining():
        with db.sessions.begin() as session:
            row = session.get(Line, line["line_id"])
            return row.available - row.allocated

    assert remaining() == 80
    await post(c, P + f"/{order['id']}/cancel", "release")
    assert remaining() == 85
    db.engine.dispose()
