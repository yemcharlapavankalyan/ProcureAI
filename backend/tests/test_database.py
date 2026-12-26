import os

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from procureai.config import load_settings
from procureai.main import create_app


@pytest.mark.anyio
async def test_connection_error(api_client, settings, monkeypatch):
    settings.postgres_password = SecretStr("synthetic-marker")
    app = create_app(settings)
    async with api_client(app) as client:

        def fail():
            raise OperationalError(None, None, Exception("synthetic-marker"))

        monkeypatch.setattr(app.state.db.engine, "raw_connection", fail)
        response = await client.get("/health/ready")
        assert response.status_code == 503
        assert "synthetic-marker" not in response.text
        assert (await client.get("/health/live")).status_code == 200


@pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1", reason="requires isolated PostgreSQL"
)
@pytest.mark.anyio
async def test_real_postgres(
    api_client,
):
    app = create_app(load_settings())
    async with api_client(app) as client:
        assert (await client.get("/health/ready")).json() == {"status": "ready"}
        sessions = app.state.db.sessions
        with sessions.begin() as session:
            session.execute(text("CREATE TEMP TABLE probe (id integer)"))
        with pytest.raises(RuntimeError), sessions.begin() as session:
            session.execute(text("INSERT INTO probe VALUES (1)"))
            raise RuntimeError("force rollback")
        with sessions.begin() as session:
            assert session.scalar(text("SELECT count(*) FROM probe")) == 0


@pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1", reason="isolated PostgreSQL"
)
@pytest.mark.anyio
async def test_outdated_schema(api_client, monkeypatch):
    app = create_app(load_settings())
    async with api_client(app) as client:
        monkeypatch.setattr(
            "procureai.database.required_revisions", lambda: {"synthetic_future_head"}
        )
        assert (await client.get("/health/ready")).status_code == 503
        assert (await client.get("/health/live")).status_code == 200
