import pytest

from procureai.config import Settings


@pytest.fixture
def settings(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    return Settings(_env_file=None, app_env="test", sarvam_api_key="synthetic-marker")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def api_client():
    import secrets
    from contextlib import asynccontextmanager

    import httpx

    @asynccontextmanager
    async def client(app, peer=None):
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(
                    app=app, client=(peer or secrets.token_hex(8), 1234)
                ),
                base_url="http://test",
            ) as session,
        ):
            yield session

    return client


@pytest.fixture
async def business(api_client):
    import secrets

    from test_workflow import auth

    from procureai.access import bootstrap
    from procureai.config import load_settings
    from procureai.main import create_app

    app = create_app(load_settings())
    async with api_client(app) as client:
        with app.state.db.sessions.begin() as session:
            tokens = [
                bootstrap(session, "Synthetic " + secrets.token_hex(8), "owner")[1]
                for _ in range(2)
            ]
        client.headers.update(auth(tokens[0]))
        yield client, auth(tokens[1])
