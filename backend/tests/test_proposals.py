import json
import os
from datetime import date, timedelta

import pytest
from test_workflow import auth

from procureai.demo import FIXTURES, populate

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.getenv("RUN_POSTGRES_TESTS") != "1", reason="requires migrated PostgreSQL"
    ),
]
ROOT = "/api/v1"
REQUESTS = ROOT + "/procurement-requests"


def key(value):
    return {"Idempotency-Key": f"synthetic-{value}"}


@pytest.fixture
async def seeded(business):
    client, other = business
    await populate(client)
    items = (await client.get(ROOT + "/inventory")).json()
    rice = next(row for row in items if row["sku"] == "R25")
    params = {
        "budget_paise": 300000,
        "deadline": str(date.today() + timedelta(days=5)),
        "product_ids": [rice["id"]],
    }
    return client, other, params, rice


async def generate(c, params):
    response = await c.post(REQUESTS, json=params, headers=key("request"))
    assert response.status_code == 200, response.text
    req = response.json()["id"]
    url = f"{REQUESTS}/{req}/plans"
    generated = await c.post(url, headers=key("plan"))
    assert generated.status_code == 200, generated.text
    return url, generated.json()


async def test_duplicate_stale_and_access(seeded):
    c, other, params, rice = seeded
    url, plan = await generate(c, params)
    assert plan["version"] == 1 and plan["stale"] is False
    assert plan["result"]["status"] == "optimal"
    assert plan["result"]["bill"]["totals"]["landed"] == 292375
    assert plan["result"]["validation"]["coverage"][0]["surplus"] == 20000
    assert (await generate(c, params))[1] == plan
    assert (
        await c.post(
            REQUESTS, headers=key("request"), json={**params, "budget_paise": 1}
        )
    ).status_code == 409
    assert (
        await c.post(REQUESTS, headers={**key("new"), **other}, json=params)
    ).status_code == 404
    assert (await c.post(REQUESTS, json=params)).status_code == 422
    path = f"{ROOT}/plans/{plan['id']}"
    for suffix in ["", "/validation", "/costs"]:
        assert (await c.get(path + suffix, headers=other)).status_code == 404
    viewer = (
        await c.post(ROOT + "/members", json={"name": "read", "role": "viewer"})
    ).json()
    assert (
        await c.post(url, headers={**auth(viewer["token"]), **key("deny")})
    ).status_code == 403
    assert (await c.get(path + "/costs")).json() == plan["result"]["bill"]
    pid = rice.pop("id")
    for field in ("org_id", "active"):
        rice.pop(field)
    rice["incoming"] += 5000
    assert (await c.put(f"{ROOT}/inventory/{pid}", json=rice)).status_code == 200
    assert (await c.get(path + "/validation")).json()["stale"]
    revised = (await c.post(url, headers=key("updated"))).json()
    assert revised["version"] == 2 and not revised["stale"]
    assert (await c.get(path)).json()["snapshot"] == plan["snapshot"]
    sid = plan["snapshot"]["offers"][0]["supplier"]
    payload = {
        "supplier_id": sid,
        "reference": "NEW",
        "issued": str(date.today()),
        "valid_until": params["deadline"],
        "lines": [
            {"unit": "kg", "size": 5, "price": "200", "description": rice["name"]}
        ],
    }
    assert (await c.post(ROOT + "/quotes", json=payload)).status_code == 201
    assert (await c.get(f"{ROOT}/plans/{revised['id']}")).json()["stale"]
    third = (await c.post(url, headers=key("third"))).json()
    assert "missing_inclusive" in third["result"]["excluded"][-1]["reasons"]


async def test_simulations(seeded):
    c, other, params, rice = seeded
    _, plan = await generate(c, params)
    path = f"{ROOT}/plans/{plan['id']}"
    before = (await c.get(ROOT + "/inventory")).json()
    a, b, _ = plan["snapshot"]["offers"]
    mapping = {
        "coastal": b["supplier"],
        "coastal_line": b["line"],
        "coastal_quote": b["quote"],
        "deccan_quote": a["quote"],
        "rice": rice["id"],
        "today": str(date.today()),
    }
    fixtures = json.loads((FIXTURES / "scenarios.json").read_text())
    for index, case in enumerate(fixtures):
        changes = case["changes"]
        for name, value in changes.items():
            if isinstance(value, dict):
                changes[name] = {str(mapping[k]): v for k, v in value.items()}
            elif isinstance(value, list):
                changes[name] = [mapping[k] for k in value]
            else:
                changes[name] = mapping.get(value, value)
        url = path + "/simulations"
        r = await c.post(url, json=changes, headers=key(index))
        assert r.status_code == 200, (case, r.text)
        sim = r.json()
        assert sim["result"]["status"] == case["status"]
        comparison = sim["comparison"]
        assert comparison["simulated"]["cost"] == case["cost"], case
        assert comparison["cost_delta"] == case["cost"] - 292375
        read = f"{ROOT}/simulations/{sim['id']}/comparison"
        assert (await c.get(read)).json() == comparison
        assert (await c.get(read, headers=other)).status_code == 404
        assert (await c.post(url, json=changes, headers=key(index))).json() == sim
    assert (await c.get(path)).json() == plan
    assert (await c.get(ROOT + "/inventory")).json() == before
    assert (
        await c.post(
            path + "/simulations",
            json={"prices": {"999999999": 4}},
            headers=key("unknown"),
        )
    ).status_code == 422


async def test_cost(seeded):
    c, other, params, _rice = seeded
    _, plan = await generate(c, params)
    ref = plan["snapshot"]["offers"][0]
    lines = (await c.get(f"{ROOT}/quotes/{ref['quote']}")).json()["lines"]
    data = {
        "deadline": params["deadline"],
        "items": [{"line_id": r["id"], "packs": r["moq"]} for r in lines],
    }
    url = ROOT + "/landed-cost"
    assert (await c.post(url, headers=other, json=data)).status_code == 404
    result = (await c.post(url, json=data)).json()
    assert result["totals"]["freight"] == 35000
    assert result["totals"]["landed"] == 494375
    data["items"][0]["packs"] = 1
    assert (await c.post(url, json=data)).status_code == 422
