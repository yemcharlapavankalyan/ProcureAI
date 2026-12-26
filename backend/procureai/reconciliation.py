"""Owner-only counter verification. No mutation or automatic stock adjustment."""

from collections import Counter
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from .access import Owner
from .models import Line, Movement, OrderLine, Product, PurchaseOrder

router = APIRouter(prefix="/api/v1", tags=["Inventory reconciliation"])


class Difference(BaseModel):
    counter: Literal[
        "on_hand",
        "reserved",
        "incoming",
        "committed_units",
        "allocated_packs",
        "order_units",
        "received_units",
    ]
    record_id: int
    expected: int
    recorded: int


class Reconciliation(BaseModel):
    consistent: bool
    orders_checked: int
    differences: list[Difference]
    difference_count: int


@router.get("/reconciliation")
def reconcile(ctx: Owner) -> Reconciliation:
    """Under the organization lock, independently sum the frozen order bills."""
    expected_stock = Counter()
    expected_packs = Counter()
    rows = {(r.order_id, r.line_id): r for r in ctx.db.scalars(ctx.query(OrderLine))}
    differences = []

    def compare(kind, pk, expected, actual):
        if expected != actual:
            differences.append(
                Difference(
                    counter=kind, record_id=pk, expected=expected, recorded=actual
                )
            )

    count = 0
    for order in ctx.db.scalars(ctx.query(PurchaseOrder).order_by(PurchaseOrder.id)):
        count += 1
        for item in order.bill["lines"]:
            row = rows.pop((order.id, item["line"]), None)
            compare(
                "order_units",
                order.id,
                item["units"],
                row.units if row and row.product_id == item["product"] else 0,
            )
            received = row.received if row else 0
            if order.status != "partial":
                compare(
                    "received_units",
                    order.id,
                    item["units"] if order.status == "received" else 0,
                    received,
                )
            if order.status != "cancelled":
                expected_packs[item["line"]] += item["packs"]
                expected_stock[item["product"]] += item["units"] - received
    for row in rows.values():
        compare("order_units", row.order_id, 0, row.units)
    # Snapshot imports and receipts both record physical deltas. Imported
    # incoming is a separate ledger from supplier order commitments.
    movements = (
        select(
            Movement.product_id,
            func.sum(Movement.delta),
            func.sum(Movement.reserved_delta),
            func.sum(Movement.inbound_delta),
        )
        .where(Movement.org_id == ctx.org)
        .group_by(Movement.product_id)
    )
    balances = {
        pk: (physical, reserved, incoming)
        for pk, physical, reserved, incoming in ctx.db.execute(movements)
    }
    products = (
        select(
            Product.id,
            Product.on_hand,
            Product.reserved,
            Product.incoming,
            Product.committed,
        )
        .where(Product.org_id == ctx.org)
        .order_by(Product.id)
    )
    for pk, physical, reserved, incoming, committed in ctx.db.execute(products):
        movement = balances.get(pk, (0, 0, 0))
        compare("on_hand", pk, movement[0], physical)
        compare("reserved", pk, movement[1], reserved)
        compare("incoming", pk, movement[2], incoming)
        compare("committed_units", pk, expected_stock.pop(pk, 0), committed)
    for pk, value in ctx.db.execute(
        select(Line.id, Line.allocated).where(Line.org_id == ctx.org).order_by(Line.id)
    ):
        compare("allocated_packs", pk, expected_packs.pop(pk, 0), value)
    for pk, value in expected_stock.items():
        compare("committed_units", pk, value, 0)
    for pk, value in expected_packs.items():
        compare("allocated_packs", pk, value, 0)
    return Reconciliation(
        consistent=not differences,
        orders_checked=count,
        differences=differences[:100],
        difference_count=len(differences),
    )
