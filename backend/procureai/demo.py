"""Synthetic Indian wholesale data. No provider calls or network requests."""

import asyncio
from datetime import date, timedelta
from pathlib import Path

import httpx

from .access import bootstrap, save_token
from .config import load_settings
from .main import create_app

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures/synthetic"


def history():
    daily = {"R25": 10000, "B10": 2000, "D5": 2000, "O1": 4000, "S1": 1000, "T1": 25}
    today = date.today()
    return "sku,day,quantity\n" + "".join(
        f"{sku},{today - timedelta(days=i)},{qty * factor // 100}\n"
        for sku, qty in daily.items()
        for i, factor in enumerate([90, 110, 100, 80, 120, 100, 100])
    )


def offers():
    def line(name, size, price, available, moq, unit="kg"):
        return {
            "description": name,
            "unit": unit,
            "size": str(size),
            "price": price,
            "available": available,
            "moq": moq,
            "gst": "5",
            "discount": "0",
            "lead_days": 4,
        }

    today = date.today()
    base = {
        "issued": str(today - timedelta(days=3)),
        "valid_until": str(today + timedelta(days=20)),
        "terms": "Net 15",
        "gst_inclusive": False,
        "handling": "0",
        "minimum_order": "0",
    }
    rice = "Sona Masoori Rice"
    return [
        (
            "Deccan Grain Supply",
            "Hyderabad",
            {
                **base,
                "reference": "SYN-101",
                "freight": "350.00",
                "lines": [
                    line(rice, 25, "1250.00", 40, 2),
                    line("కందిపప్పు", 5, "625.00", 60, 3),
                ],
            },
        ),
        (
            "Coastal Wholesale",
            "Vijayawada",
            {
                **base,
                "reference": "SYN-202",
                "freight": "220.00",
                "lines": [
                    line(rice, 10, "515.00", 85, 5),
                    line("Sunflower Oil", 1, "134.50", 120, 12, "l"),
                ],
            },
        ),
        (
            "Sample Traders",
            "Bengaluru",
            {
                **base,
                "reference": "SYN-303",
                "valid_until": str(today - timedelta(days=1)),
                "lines": [
                    line("Rice", 10, "405.00", 10, 1),
                    line(rice, 25, "1100.00", 3, 1),
                ],
            },
        ),
    ]


async def populate(client):
    for kind, body in [
        ("inventory", (FIXTURES / "inventory.csv").read_bytes()),
        ("sales", history().encode()),
    ]:
        response = await client.post(
            "/api/v1/imports/" + kind,
            content=body,
            headers={"Content-Type": "text/csv"},
        )
        response.raise_for_status()
    for name, city, quote in offers():
        response = await client.post(
            "/api/v1/suppliers", json={"name": name, "city": city}
        )
        response.raise_for_status()
        response = await client.post(
            "/api/v1/quotes", json={**quote, "supplier_id": response.json()["id"]}
        )
        response.raise_for_status()


async def main():
    settings = load_settings()
    if settings.app_env != "development":
        raise SystemExit("Only available in development")
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        with app.state.db.sessions.begin() as session:
            _, token = bootstrap(session, "Synthetic Kirana Distribution", "demo-owner")
            destination = save_token(token)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://demo",
            headers={"Authorization": "Bearer " + token},
        ) as client:
            await populate(client)
        print("Synthetic owner credential saved to", destination)


if __name__ == "__main__":
    asyncio.run(main())
