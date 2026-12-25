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
