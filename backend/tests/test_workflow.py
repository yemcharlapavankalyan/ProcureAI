import os
import secrets

import pytest

from procureai.access import bootstrap
from procureai.config import load_settings
from procureai.main import create_app

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.getenv("RUN_POSTGRES_TESTS") != "1", reason="requires migrated PostgreSQL"
    ),
]


def auth(token):
    return {"Authorization": "Bearer " + token}


@pytest.fixture
async def business(api_client):
    app = create_app(load_settings())
    async with api_client(app) as client:
        with app.state.db.sessions.begin() as session:
            tokens = [
                bootstrap(session, "Synthetic " + secrets.token_hex(8), "owner")[1]
                for _ in range(2)
            ]
        client.headers.update(auth(tokens[0]))
        yield client, auth(tokens[1])


async def test_roles(business):
    c, other = business
    assert (await c.get("/api/v1/me", headers=auth("invalid"))).status_code == 401
    member = (
        await c.post("/api/v1/members", json={"name": "reader", "role": "viewer"})
    ).json()
    path = f"/api/v1/members/{member['id']}"
    assert (await c.delete(path, headers=other)).status_code == 404
    assert (await c.delete(path, headers=auth(member["token"]))).status_code == 403
    assert (await c.delete(path)).status_code == 200
    assert (await c.get("/api/v1/me", headers=auth(member["token"]))).status_code == 401
    assert len((await c.get("/api/v1/audit")).json()) == 2


async def batch(c, kind, text):
    return await c.post(
        "/api/v1/imports/" + kind,
        content=text.encode(),
        headers={"content-type": "text/csv"},
    )


async def test_inventory(business):
    from datetime import date

    c, other = business
    header = "sku,name,category,unit,on_hand,incoming,reserved,safety,reorder\n"
    row = "R,Rice,Grain,piece,8,3,2,1,10\n"
    url = "/api/v1/inventory"
    bad = await batch(c, "inventory", header + row + row + "A,Oil,Oils,ml,-1,0,0,0,0\n")
    assert [r["row"] for r in bad.json()["error"]["rows"]] == [3, 4]
    assert (await c.get(url)).json() == []
    assert (await batch(c, "inventory", header + row)).status_code == 200
    assert (await batch(c, "inventory", header + row)).status_code == 422
    product = (await c.get(url + "?q=ric&category=Grain&limit=1")).json()[0]
    path = url + "/" + str(product["id"])
    assert (await c.get(path, headers=other)).status_code == 404
    assert (await c.delete(path)).status_code == 409
    assert (await c.get("/api/v1/shortages")).json()[0]["demand"] is None
    sales = f"sku,day,quantity\nR,{date.today()},5\n"
    assert (await batch(c, "sales", sales)).status_code == 200
    assert (await batch(c, "sales", sales)).status_code == 422
    gap = (await c.get("/api/v1/shortages?window=1&horizon=3")).json()[0]
    assert gap["shortage"] == 7 and gap["projected"] == 9
    data = {
        "sku": "R",
        "name": "Rice",
        "category": "Grain",
        "unit": "piece",
        "on_hand": 0,
    }
    assert (await c.put(path, json=data)).status_code == 200
    assert (await c.get(path + "/movements")).json()[0]["delta"] == -8
    assert (await c.delete(path)).status_code == 200
    assert (await c.get(path)).status_code == 404
