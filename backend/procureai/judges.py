"""Time-limited, synthetic, offline demonstration. No public tenant creation."""

import json
import secrets
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import Response
from sqlalchemy import select

from .access import Context, Read, bootstrap, save_token, utc
from .config import load_settings
from .database import Database
from .documents import Storage
from .intent_eval import CASES
from .inventory import import_rows
from .models import Organization, Product
from .sarvam import SarvamError
from .supply import Profile, Quotation, create_quote, supplier

router = APIRouter(prefix="/api/v1/demo", tags=["Synthetic demonstration"])
SAMPLES = ("SYN-101.pdf", "SYN-202.pdf")


def prompts():
    due = str(date.today() + timedelta(days=7))
    return {
        text.replace("2027-01-15", due): (lang, action)
        for lang, text, action in CASES[:8]
    }


class Offline:
    def __init__(self):
        self.metrics = []

    def chat(self, purpose, system, text):
        if purpose != "intent" or text not in prompts():
            # Deliberately select the localized deterministic explanation.
            raise SarvamError("offline_demo")
        lang, action = prompts()[text]
        result = {"action": action, "language": lang}
        if action != "shortages":
            result["products"] = [{"name": "R25"}]
        if action == "plan":
            result.update(
                currency="INR",
                budget="3000",
                deadline=str(date.today() + timedelta(days=7)),
            )
        return json.dumps(result)


def seed(session):
    from .demo import FIXTURES, history, offers

    settings = session.info["settings"]
    if (
        not settings.demo_mode
        or settings.postgres_db != "procureai_demo"
        and settings.app_env != "test"
    ):
        raise RuntimeError("Dedicated demo mode required")
    actor, token = bootstrap(
        session, "Synthetic judge " + secrets.token_hex(10), "Synthetic owner"
    )
    ctx = Context(session, actor)
    until = utc() + timedelta(minutes=settings.demo_minutes)
    session.get(Organization, ctx.org).demo_until = until
    actor.expires_at = until
    for kind, raw in [
        ("inventory", (FIXTURES / "inventory.csv").read_bytes()),
        ("sales", history().encode()),
    ]:
        if not isinstance(import_rows(kind, ctx, raw), dict):
            raise TypeError("Invalid synthetic fixtures")
    for name, city, quote in offers():
        seller = supplier(Profile(name=name, city=city), ctx)
        create_quote(Quotation(**quote, supplier_id=seller.id), ctx)
    for sample in SAMPLES:
        Storage.save(ctx, (FIXTURES / sample).read_bytes())
    return token


@router.get("/guide")
def guide(ctx: Read):
    product = ctx.db.scalar(
        select(Product.id).where(Product.org_id == ctx.org, Product.sku == "R25")
    )
    return {
        "synthetic": True,
        "provider": "offline fixtures",
        "expires_at": ctx.user.expires_at,
        "messages": list(prompts()),
        "purchase_scenarios": [
            {
                "product_ids": [product],
                "deadline": date.today() + timedelta(days=7),
                "budget_paise": amount,
            }
            for amount in (300000, 292375, 250000)
        ],
        "sample_pdfs": SAMPLES,
        "review_text": "Synthetic review",
    }


@router.get("/samples/{sample}")
def pdf(sample: Literal["SYN-101.pdf", "SYN-202.pdf"], ctx: Read):
    from .demo import FIXTURES

    return Response(
        (FIXTURES / sample).read_bytes(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={sample}"},
    )


if __name__ == "__main__":
    config = load_settings()
    with Database(config).sessions.begin() as db:
        path = save_token(seed(db))
    print("Synthetic session credential file", path)
