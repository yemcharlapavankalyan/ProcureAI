"""Synthetic shared-limit, credential and judge acceptance tests."""

import asyncio
import json
import os
import secrets
from datetime import timedelta

import httpx
import pytest
from test_agent import key
from test_language import wav
from test_workflow import auth

from procureai.access import bootstrap, utc
from procureai.config import Limits, load_settings
from procureai.demo import FIXTURES
from procureai.document_ai import DocumentAI
from procureai.judges import seed
from procureai.language import Providers
from procureai.limits import Meter, Restricted
from procureai.main import create_app
from procureai.models import User

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.getenv("RUN_POSTGRES_TESTS") != "1", reason="isolated database"
    ),
]
BASE = "/api/v1"
CONVO = BASE + "/agent/conversations"


def config(**changes):
    return load_settings().model_copy(
        update={"app_env": "test", "sarvam_retries": 0, **changes}
    )


def owner(app):
    with app.state.db.sessions.begin() as db:
        return bootstrap(db, "Synthetic " + secrets.token_hex(8), "operator")


async def test_rotation_revoke_and_expiry(api_client):
    app = create_app(config())
    async with api_client(app) as c:
        actor, token = owner(app)
        r = await c.post(BASE + "/session/rotate", headers=auth(token))
        assert r.status_code == 200
        fresh = auth(r.json()["token"])
        assert (await c.get(BASE + "/me", headers=auth(token))).status_code == 401
        assert (await c.get(BASE + "/session", headers=fresh)).json()["demo"] is False
        assert (
            await c.post(BASE + "/session/revoke", headers=fresh)
        ).status_code == 200
        assert (await c.get(BASE + "/me", headers=fresh)).status_code == 401
        for field in ["expires_at", "last_seen"]:
            actor, token = owner(app)
            with app.state.db.sessions.begin() as db:
                setattr(db.get(User, actor.id), field, utc() - timedelta(days=45))
            assert (await c.get(BASE + "/me", headers=auth(token))).status_code == 401


async def test_recover_revoked_owner(api_client):
    from procureai.access import recover_owner
    from procureai.models import Organization

    app = create_app(config())
    async with api_client(app) as c:
        actor, token = owner(app)
        assert (
            await c.post(BASE + "/session/revoke", headers=auth(token))
        ).status_code == 200
        with app.state.db.sessions.begin() as db:
            name = db.get(Organization, actor.org_id).name
            with pytest.raises(SystemExit):
                recover_owner(db, name, "wrong owner")
            new = recover_owner(db, name, actor.name)
        assert (await c.get(BASE + "/me", headers=auth(token))).status_code == 401
        events = (await c.get(BASE + "/audit", headers=auth(new))).json()
        assert events[0]["action"] == "owner.recovered"


async def test_shared_failures(api_client, monkeypatch):
    monkeypatch.setattr("procureai.limits.now", lambda db: 1800000000)
    cfg = config(limits=Limits(failures_per_minute=1))
    peer = secrets.token_hex(8)
    async with (
        api_client(create_app(cfg), peer) as a,
        api_client(create_app(cfg), peer) as b,
    ):
        assert (await a.get(BASE + "/me")).status_code == 401
        r = await b.get(BASE + "/me", headers=auth("synthetic-unknown"))
        assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


async def test_shared_org_quota(api_client, monkeypatch):
    monkeypatch.setattr("procureai.limits.now", lambda db: 1800000000)
    cfg = config(limits=Limits(requests_per_minute=2))
    app = create_app(cfg)
    async with api_client(app) as a, api_client(create_app(cfg)) as b:
        _, token = owner(app)
        results = await asyncio.gather(
            *(client.get(BASE + "/me", headers=auth(token)) for client in (a, b, a, b))
        )
        assert sorted(r.status_code for r in results) == [200, 200, 429, 429]
        _, other = owner(app)
        assert (await b.get(BASE + "/me", headers=auth(other))).status_code == 200


async def test_meter_and_disabled(api_client):
    from types import SimpleNamespace

    cfg = config(
        limits=Limits(concurrent=1, provider_per_day=2, audio_seconds_per_day=1)
    )
    app = create_app(cfg)
    async with api_client(app) as c:
        actor, token = owner(app)
        meter = Meter(SimpleNamespace(app=app, client=None))
        with meter.admit(actor.org_id):
            assert (await c.get(BASE + "/me", headers=auth(token))).status_code == 429
            meter.reserve("saaras", audio_ms=1000)
            with pytest.raises(Restricted, match="429"):
                meter.reserve("saaras", audio_ms=1000)
            meter.reserve("mayura")
            with pytest.raises(Restricted, match="429"):
                meter.reserve("105b")
            cfg.providers_disabled = True
            with pytest.raises(Restricted, match="503"):
                meter.reserve("document")
        usage = (await c.get(BASE + "/usage", headers=auth(token))).json()
        assert usage["counters"]["provider_attempts"] == 2


async def test_provider_attempts(api_client):
    from pydantic import SecretStr

    cfg = config(
        sarvam_api_key=SecretStr("synthetic"),
        limits=Limits(provider_per_day=2),
        sarvam_retries=1,
    )
    calls = []

    def handle(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "model": "sarvam-105b",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps({"action": "inventory"}),
                        }
                    }
                ],
                "usage": {"total_tokens": 77},
            },
        )

    app = create_app(cfg)
    async with api_client(app) as c:
        app.state.agent_factory = lambda: Providers(cfg, httpx.MockTransport(handle))
        _, token = owner(app)
        c.headers.update(auth(token))
        convo = (await c.post(CONVO, json={}, headers=key(1))).json()
        path = CONVO + f"/{convo['id']}/messages"
        for i, status in [(2, 200), (2, 200), (3, 429)]:
            r = await c.post(path, json={"text": "show inventory"}, headers=key(i))
            assert r.status_code == status
        assert len(calls) == 2
        counters = (await c.get(BASE + "/usage")).json()["counters"]
        assert counters["reported_tokens"] == 77 and counters["105b_attempts"] == 2
        assert (await c.get(CONVO + f"/{convo['id']}")).json()["active_run"] is None


async def test_documents_and_uploads(api_client):
    from pydantic import SecretStr

    app = create_app(
        config(
            sarvam_api_key=SecretStr("synthetic"),
            limits=Limits(documents_per_day=1, upload_per_minute=2),
        )
    )
    async with api_client(app) as c:
        _, token = owner(app)
        c.headers.update(auth(token))
        app.state.extractor = DocumentAI(
            app.state.settings,
            httpx.MockTransport(
                lambda req: httpx.Response(200, json={"job_id": "synthetic"})
            ),
        )
        for name, status in [("SYN-101.pdf", 200), ("SYN-202.pdf", 429)]:
            row = (
                await c.post(
                    BASE + "/documents",
                    content=(FIXTURES / name).read_bytes(),
                    headers={"Content-Type": "application/pdf"},
                )
            ).json()
            path = BASE + f"/documents/{row['id']}"
            assert (await c.post(path + "/extract")).status_code == status
            if status == 429:
                assert (await c.get(path)).json()["status"] == "uploaded"
        assert (
            await c.post(
                BASE + "/documents",
                content=b"bad",
                headers={"Content-Type": "application/pdf"},
            )
        ).status_code == 429


async def test_demo(api_client):
    cfg = config(demo_mode=True)
    app = create_app(cfg)
    async with api_client(app) as c, api_client(create_app(config())) as ordinary:
        with app.state.db.sessions.begin() as db:
            first, second = seed(db), seed(db)
        _, regular = owner(app)
        assert (await c.get(BASE + "/me", headers=auth(regular))).status_code == 401
        assert (
            await ordinary.get(BASE + "/me", headers=auth(first))
        ).status_code == 401
        c.headers.update(auth(first))
        guide = (await c.get(BASE + "/demo/guide")).json()
        assert guide["synthetic"] and len(guide["messages"]) == 8
        for name in guide["sample_pdfs"]:
            assert (await c.get(BASE + "/demo/samples/" + name)).content.startswith(
                b"%PDF"
            )
        for path, body in [
            ("/members", {"name": "guest", "role": "viewer"}),
            ("/session/rotate", {}),
        ]:
            assert (await c.post(BASE + path, json=body)).status_code == 403
        for i, msg in enumerate(guide["messages"][:5]):
            cid = (await c.post(CONVO, json={}, headers=key(i))).json()["id"]
            run = (
                await c.post(
                    f"{CONVO}/{cid}/messages",
                    json={"text": msg},
                    headers=key("message" + str(i)),
                )
            ).json()
            assert run["status"] == "completed" and run["metrics"] == []
            plan = run["response"]["evidence"]
            assert plan["result"]["bill"]["totals"]["landed"] == 292375
        assert (
            await c.get(BASE + f"/plans/{plan['id']}", headers=auth(second))
        ).status_code == 404
        assert (
            await c.post(
                f"{CONVO}/{cid}/voice",
                content=wav(),
                headers={"Content-Type": "audio/wav", **key("voice")},
            )
        ).status_code == 403
        review = (
            await c.post(
                BASE + f"/plans/{plan['id']}/submit",
                json={"version": 1},
                headers=key("submit"),
            )
        ).json()
        path = BASE + f"/approvals/{review['id']}"
        assert (
            await c.post(path + "/approve", json={}, headers=key("approve"))
        ).status_code == 200
        assert (
            len(
                (await c.post(path + "/execute", headers=key("execute"))).json()[
                    "orders"
                ]
            )
            == 1
        )


async def test_demo_expiry_and_emergency_stops(api_client):
    from types import SimpleNamespace

    from sqlalchemy import select

    from procureai.access import digest
    from procureai.models import Organization

    cfg = config(demo_mode=True)
    app = create_app(cfg)
    async with api_client(app) as c:
        with app.state.db.sessions.begin() as db:
            token = seed(db)
            actor = db.scalar(select(User).where(User.digest == digest(token)))
            org = db.get(Organization, actor.org_id)
            org.demo_until = utc() - timedelta(seconds=1)
        assert (await c.get(BASE + "/me", headers=auth(token))).status_code == 401

    cfg = config(disabled_providers={"bulbul"})
    app = create_app(cfg)
    async with api_client(app) as c:
        actor, token = owner(app)
        meter = Meter(SimpleNamespace(app=app, client=None))
        with meter.admit(actor.org_id):
            with pytest.raises(Restricted, match="503"):
                meter.reserve("bulbul", audio_ms=30000)
            meter.reserve("saaras", audio_ms=1234)
            cfg.disabled_providers.clear()
            stamp = meter.reserve("bulbul", audio_ms=30000)
            meter.measured(stamp, output_ms=4000)
        usage = (await c.get(BASE + "/usage", headers=auth(token))).json()["counters"]
        assert usage["provider_attempts"] == 2
        assert usage["audio_reserved_ms"] == 5234
        assert usage["synthesized_ms"] == 4000
