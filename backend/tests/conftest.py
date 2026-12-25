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
    from contextlib import asynccontextmanager

    import httpx

    @asynccontextmanager
    async def client(app):
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as session,
        ):
            yield session

    return client
