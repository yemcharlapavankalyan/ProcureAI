"""Phase 7 synthetic procurement acceptance and isolation exercises."""

import asyncio
import os
import secrets
from datetime import date, timedelta
from time import monotonic

import pytest
from fastapi import HTTPException
from test_orders import post, ready
from test_proposals import generate, key
from test_proposals import seeded as seeded  # noqa: PLC0414
from test_workflow import auth

from procureai.access import Context, bootstrap, writer
from procureai.config import load_settings
from procureai.database import Database
from procureai.models import Line, Product, User

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.getenv("RUN_POSTGRES_TESTS") != "1", reason="isolated PostgreSQL"
    ),
]
ROOT = "/api/v1"
REPORT = ROOT + "/reconciliation"


async def test_prd_acceptance(business):
    c, other = business

    async def create(path, data):
        return (await c.post(ROOT + path, json=data)).raise_for_status().json()

    csv = "sku,name,category,unit,on_hand,reorder\nSYN12,Synthetic Soap,Household,piece,2,12\n"
    assert (
        await c.post(
            ROOT + "/imports/inventory",
            content=csv,
            headers={"Content-Type": "text/csv"},
        )
    ).is_success
    product = (await c.get(ROOT + "/shortages")).json()[0]
    assert product["shortage"] == 10
    today = date.today()
    due = str(today + timedelta(days=7))
    ids = []
    for name, price, freight, minimum in [("A", 90, 100, 1), ("B", 88, 0, 10)]:
        supplier = await create(
            "/suppliers", {"name": "Synthetic " + name, "city": "Pune"}
        )
        ids.append(supplier["id"])
        await create(
            "/quotes",
            {
                "supplier_id": ids[-1],
                "issued": str(today),
                "valid_until": due,
                "reference": "SYN-" + name,
                "terms": "Net 15",
                "gst_inclusive": False,
                "freight": freight,
                "minimum_order": 0,
                "handling": 0,
                "lines": [
                    {
                        "description": "Synthetic Soap",
                        "unit": "piece",
                        "size": 1,
                        "price": price,
                        "gst": 0,
                        "discount": 0,
                        "available": 20,
                        "moq": minimum,
                        "lead_days": 1,
                    }
                ],
            },
        )
    params = {
        "budget_paise": 90000,
        "deadline": due,
        "product_ids": [product["product_id"]],
    }
    path, plan = await generate(c, params)
    result = plan["result"]
    assert result["selection"][0]["supplier"] == ids[1]
    assert (
        result["bill"]["totals"]["landed"] == 88000
        and result["validation"]["remaining"] == 2000
    )
    trial = await post(
        c, ROOT + f"/plans/{plan['id']}/simulations", "trial", {"budget_paise": 85000}
    )
    alt = trial["result"]
    assert (
        alt["selection"][0]["supplier"] == ids[0]
        and alt["bill"]["totals"]["landed"] == 82000
    )
    assert alt["validation"]["coverage"][0]["unfulfilled"] == 2
    for i in [1, 2]:
        if i == 2:
            plan = await post(c, path, "regenerate")
        review = await post(
            c, ROOT + f"/plans/{plan['id']}/submit", "submit" + str(i), {"version": i}
        )
        url = ROOT + f"/approvals/{review['id']}"
        if i == 1:
            await post(c, url + "/reject", "reject", {"reason": "Synthetic rejection"})
            assert (await c.get(ROOT + "/purchase-orders")).json() == []
    await post(c, url + "/approve", "approve", {})
    first = await post(c, url + "/execute", "issue")
    assert first == await post(c, url + "/execute", "issue")
    assert len(first["orders"]) == 1
    assert (await c.get(REPORT)).json()["consistent"]
    assert (await c.get(REPORT, headers=other)).json()["orders_checked"] == 0
    audit = (await c.get(ROOT + "/procurement-audit")).json()
    assert sum(r["action"] == "order.issued" for r in audit) == 1


async def test_counter_drift(seeded):
    c, _, params, item = seeded
    url, _ = await ready(c, params)
    order = (await post(c, url + "/execute", "exec"))["orders"][0]
    line = order["lines"][0]["line_id"]
    await post(
        c,
        ROOT + f"/purchase-orders/{order['id']}/receipts",
        "part",
        {"lines": [{"line_id": line, "units": 10000}]},
    )
    assert (await c.get(REPORT)).json()["consistent"]
    db = Database(load_settings())
    with db.sessions.begin() as session:
        product = session.get(Product, item["id"])
        product.committed -= 1
        product.on_hand += 5
        product.reserved += 1
        product.incoming += 8
        session.get(Line, line).allocated += 1
    db.engine.dispose()
    result = (await c.get(REPORT)).json()
    assert not result["consistent"] and result["difference_count"] == 5
    assert {r["counter"] for r in result["differences"]} == {
        "on_hand",
        "reserved",
        "incoming",
        "committed_units",
        "allocated_packs",
    }
    assert (await c.get(REPORT)).json() == result
    token = (
        await c.post(ROOT + "/members", json={"name": "Synthetic", "role": "editor"})
    ).json()["token"]
    assert (await c.get(REPORT, headers=auth(token))).status_code == 403


async def test_revocation_between_auth_and_write(business):
    c, _ = business
    row = (
        await c.post(ROOT + "/members", json={"name": "Synthetic", "role": "editor"})
    ).json()
    db = Database(load_settings())
    with db.sessions.begin() as session:
        actor = session.get(User, row["id"])
        assert actor.active
        assert (await c.delete(ROOT + f"/members/{actor.id}")).is_success
        with pytest.raises(HTTPException) as exc:
            writer(Context(session, actor))
        assert exc.value.status_code == 403
    db.engine.dispose()


async def test_isolated_burst(business):
    c, _ = business
    db = Database(load_settings())
    with db.sessions.begin() as session:
        tenants = [
            bootstrap(session, "Synthetic " + secrets.token_hex(8), "tester")
            for _ in range(4)
        ]
    db.engine.dispose()

    async def check(index):
        user, token = tenants[index % 4]
        start = monotonic()
        response = await c.post(
            ROOT + "/agent/conversations",
            headers={**auth(token), **key("shared")},
            json={},
        )
        convo = response.raise_for_status().json()["id"]
        profile = (
            (await c.get(ROOT + "/me", headers=auth(token))).raise_for_status().json()
        )
        assert profile["organization"] == user.org_id
        return convo, round(1000 * (monotonic() - start))

    results = []
    for _ in range(4):
        results.extend(await asyncio.gather(*(check(i) for i in range(8))))
    ids = [x[0] for x in results]
    assert len(set(ids)) == 4 and ids == ids[:4] * 8
    for i, (_user, token) in enumerate(tenants):
        r = await c.get(
            ROOT + f"/agent/conversations/{ids[(i + 1) % 4]}", headers=auth(token)
        )
        assert r.status_code == 404
    times = sorted(t for _, t in results)
    print(
        "Synthetic paired requests",
        len(times),
        "p50 ms",
        times[15],
        "p95 ms",
        times[30],
    )
