"""Opt-in live synthetic evaluation on an isolated database. No customer prompts."""

import asyncio
import json
import secrets
from datetime import date, timedelta

import httpx

from .access import bootstrap
from .config import load_settings
from .demo import populate
from .intent_eval import CASES
from .main import create_app

ROOT = "/api/v1/agent"


def score(report, lang, due):
    expected = report["expected"]
    tools = ["resolve_references"]
    clarification = report["case"] == 8
    if not clarification:
        tools.extend(
            {
                "plan": ["create_request", "generate_proposal"],
                "compare": ["compare_quotations"],
                "shortages": ["detect_shortages"],
                "inventory": ["search_inventory"],
                "simulate": ["simulate"],
            }[expected]
        )
    matched = report["action"] == expected
    routed = report["tools"] == tools
    ok = matched and routed and report["lang"] == lang
    if clarification:
        ok = ok and report["status"] == "clarification" and report["issue"] == "budget"
    elif expected in {"plan", "simulate"}:
        plan = expected == "plan"
        ok = (
            ok
            and report["status"] == "completed"
            and report.get("sku")
            and report["deadline"] == due
            and report["validated"]
            and (
                (
                    report["budget"],
                    report["cost"],
                    report["remaining"],
                    report["solver"],
                )
                == (
                    (300000, 292375, 7625, "optimal")
                    if plan
                    else (250000, 0, 250000, "infeasible")
                )
            )
        )
    else:
        ok = (
            ok
            and report["status"] == "completed"
            and report["rows"]
            == {"inventory": 1, "compare": 3, "shortages": 6}[expected]
        )
    return {"intent_match": matched, "tools_match": routed, "task_match": bool(ok)}


async def evaluate(audio_dir=None):
    cfg = load_settings()
    if cfg.app_env != "test":
        raise SystemExit("Use APP_ENV=test with a migrated synthetic database")
    app = create_app(
        cfg.model_copy(update={"agent_enabled": True, "sarvam_retries": 0})
    )
    async with app.router.lifespan_context(app):
        with app.state.db.sessions.begin() as db:
            _, token = bootstrap(
                db, "Synthetic evaluation " + secrets.token_hex(6), "evaluator"
            )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://synthetic",
            headers={"Authorization": "Bearer " + token},
        ) as client:
            await populate(client)
            product = (await client.get("/api/v1/inventory?q=R25")).json()[0]["id"]
            plan = None
            due = str(date.today() + timedelta(days=20))
            for n, (lang, text, expected) in enumerate(CASES):
                text = text.replace("2027-01-15", due)
                if expected == "simulate":
                    if not plan:
                        continue
                    text = text.replace("plan 7", f"plan {plan}")
                convo = (
                    await client.post(
                        ROOT + "/conversations",
                        headers={"Idempotency-Key": f"synthetic-{n}"},
                        json={"language": lang},
                    )
                ).json()
                response = await client.post(
                    ROOT + f"/conversations/{convo['id']}/messages",
                    headers={"Idempotency-Key": f"synthetic-message-{n}"},
                    json={"text": text},
                )
                if response.status_code != 200:
                    print(n, response.status_code, flush=True)
                    continue
                run = response.json()
                answer = run["response"] or {}
                data = answer.get("evidence") or {}
                tools = (await client.get(ROOT + f"/runs/{run['id']}/tools")).json()
                report = {
                    "case": n,
                    "lang": answer.get("language"),
                    "expected": expected,
                    "action": answer.get("action"),
                    "status": run["status"],
                    "issue": answer.get("issue"),
                    "error": run["error"],
                    "source": answer.get("source"),
                    "tools": [t["tool"] for t in tools],
                    "metrics": run["metrics"],
                    "rows": len(data) if isinstance(data, list) else None,
                }
                if isinstance(data, dict) and data.get("result"):
                    result = data["result"]
                    params = data["snapshot"]["parameters"]
                    report.update(
                        {
                            "remaining": result["validation"]["remaining"],
                            "reason": result.get("reason"),
                            "validated": result["validation"]["valid"],
                            "solver": result["status"],
                            "cost": result["bill"]["totals"]["landed"],
                            "budget": params["budget_paise"],
                            "deadline": params["deadline"],
                            "sku": params["product_ids"] == [product],
                        }
                    )
                    if expected == "plan" and run["status"] == "completed":
                        plan = data["id"]
                        print("SUMMARY", answer["summary"], flush=True)
                        if audio_dir and n < 5:
                            speech = ROOT + f"/runs/{run['id']}/speech"
                            ready = await client.post(
                                speech,
                                headers={"Idempotency-Key": f"synthetic-speech-{n}"},
                            )
                            report["audio"] = ready.status_code
                            if ready.is_success:
                                audio = (await client.get(speech)).raise_for_status()
                                (audio_dir / f"summary-{lang}.wav").write_bytes(
                                    audio.content
                                )
                                report["metrics"] = (
                                    await client.get(ROOT + f"/runs/{run['id']}")
                                ).json()["metrics"]
                report.update(score(report, lang, due))
                print(json.dumps(report), flush=True)


if __name__ == "__main__":
    asyncio.run(evaluate())
