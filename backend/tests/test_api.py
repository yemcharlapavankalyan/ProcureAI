import json

import pytest
from pydantic import ValidationError

from procureai.config import Settings
from procureai.main import create_app
from procureai.observability import logger


@pytest.mark.parametrize(
    "bad",
    [
        {"sarvam_retries": 3},
        {"sarvam_timeout_seconds": 0},
        {"postgres_port": 70000},
        {"cors_origins": ["*"]},
        {"app_env": "typo"},
        {"sarvam_api_key": "bad key"},
    ],
)
def test_settings(settings, bad):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **bad)
    assert "synthetic-marker" not in repr(settings)


@pytest.mark.anyio
async def test_routes(api_client, settings):
    app = create_app(settings)
    async with api_client(app) as client:
        live = await client.get("/health/live")
        assert live.json() == {"status": "live"}
        assert (await client.get("/api/v1/info")).json() == {
            "name": "ProcureAI",
            "api_version": "v1",
        }
        assert (await client.get("/docs")).status_code == 200
        assert set((await client.get("/openapi.json")).json()["paths"]) >= {
            "/health/live",
            "/health/ready",
            "/api/v1/info",
        }
        for response, status in [
            (await client.get("/health/ready"), 503),
            (await client.post("/health/live"), 405),
            (await client.get("/missing"), 404),
        ]:
            assert response.status_code == status
            assert (
                response.json()["error"]["request_id"]
                == response.headers["X-Request-ID"]
                != live.headers["X-Request-ID"]
            )


@pytest.mark.anyio
async def test_errors(api_client, settings, caplog):
    app = create_app(settings)

    @app.get("/broken")
    def broken(value: int):
        raise RuntimeError("synthetic-marker")

    logger.addHandler(caplog.handler)
    try:
        async with api_client(app) as client:
            for value, status in [("synthetic-marker", 422), ("1", 500)]:
                r = await client.get(
                    "/broken",
                    params={"value": value},
                    headers={"X-Request-ID": "synthetic-marker"},
                )
                assert r.status_code == status
                assert "synthetic-marker" not in r.text + caplog.text
                assert (
                    json.loads(caplog.records[-1].message)["request_id"]
                    == r.headers["X-Request-ID"]
                )
    finally:
        logger.removeHandler(caplog.handler)


@pytest.mark.anyio
async def test_production_and_cors(api_client, settings):
    origin = "https://demo.example"
    settings.app_env = "production"
    settings.cors_origins = [origin]
    app = create_app(settings)
    async with api_client(app) as client:
        assert (await client.get("/docs")).status_code == 404
        assert (await client.get("/health/live", headers={"Origin": origin})).headers[
            "access-control-allow-origin"
        ] == origin
        assert (
            "access-control-allow-origin"
            not in (
                await client.get(
                    "/health/live", headers={"Origin": "https://other.example"}
                )
            ).headers
        )
