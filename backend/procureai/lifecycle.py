"""Transactional review and fulfillment services. Call mutations under the organization write lock."""

import json
from datetime import date, timedelta

from sqlalchemy import func, select

from .access import digest
from .models import (
    Audit,
    Decision,
    Line,
    Movement,
    OrderLine,
    Plan,
    ProcurementRequest,
    Product,
    PurchaseOrder,
    Review,
)
from .observability import request_id
from .planning import problem
from .proposals import stale
from .validation import validate


class Conflict(Exception):
    """Static, safe reason for a refused transition."""


def fingerprint(*values):
    return digest(
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
    )


def audit(ctx, action, target, **changes):
    ctx.db.add(
        Audit(
            org_id=ctx.org,
            actor=ctx.user.id,
            action=action,
            target=target,
            changes=changes,
            correlation=request_id.get(),
        )
    )


def binding(plan):
    return fingerprint(
        plan.org_id, plan.request_id, plan.id, plan.version, plan.snapshot, plan.result
    )


def current(ctx, plan):
    request = ctx.get(ProcurementRequest, plan.request_id)
    latest = ctx.db.scalar(
        select(func.max(Plan.version)).where(
            Plan.org_id == ctx.org, Plan.request_id == plan.request_id
        )
    )
    if (
        latest != plan.version
        or request.parameters != plan.snapshot["parameters"]
        or stale(ctx, plan.snapshot)
    ):
        return False
    check = validate(problem(plan.snapshot), plan.result)
    return (
        check["valid"]
        and check["checked_selection"]
        and check == plan.result["validation"]
    )


def decision(ctx, review):
    return ctx.db.scalar(ctx.query(Decision).where(Decision.review_id == review.id))


def effective(ctx, review, plan):
    if review.status not in {"approved", "pending"}:
        return review.status
    if date.today() > review.expires:
        return "expired"
    if (
        review.fingerprint != binding(plan)
        or review.version != plan.version
        or review.request_id != plan.request_id
        or review.policy != plan.snapshot["policy"]
        or review.selection != plan.result["selection"]
        or review.total != plan.result["bill"]["totals"]["landed"]
        or not current(ctx, plan)
    ):
        return "stale"
    return review.status


def transition(ctx, review, status):
    audit(
        ctx,
        "review." + status,
        review.id,
        plan=review.plan_id,
        before=review.status,
        after=status,
    )
    review.status = status


def submit(ctx, plan_id, version):
    plan = ctx.get(Plan, plan_id, True)
    if ctx.db.scalar(ctx.query(Review).where(Review.plan_id == plan.id)):
        raise Conflict("Already submitted. Generate a new version to resubmit.")
    if not plan.result.get("selection"):
        raise Conflict(
            "Only validated proposals with selected offers can be submitted."
        )
    if version != plan.version or not current(ctx, plan):
        raise Conflict("Stale proposal. Regenerate and review the new version.")
    review = Review(
        org_id=ctx.org,
        actor=ctx.user.id,
        plan_id=plan.id,
        request_id=plan.request_id,
        version=version,
        fingerprint=binding(plan),
        policy=plan.snapshot["policy"],
        total=plan.result["bill"]["totals"]["landed"],
        selection=plan.result["selection"],
        expires=date.today(),
        status="pending",
    )
    ctx.db.add(review)
    ctx.db.flush()
    audit(
        ctx,
        "review.submitted",
        review.id,
        plan=plan.id,
        version=version,
        before="draft",
        after="pending",
    )
    return review


def require(ctx, review, status):
    if review.status != status:
        raise Conflict("Invalid review state. Check approval history.")
    plan = ctx.get(Plan, review.plan_id, True)
    actual = effective(ctx, review, plan)
    if actual != status:
        raise Conflict("Proposal " + actual + ". Regenerate and obtain fresh approval.")
    return plan


def decide(ctx, review_id, outcome, note):
    review = ctx.get(Review, review_id, True)
    require(ctx, review, "pending")
    ctx.db.add(
        Decision(
            org_id=ctx.org,
            review_id=review.id,
            actor=ctx.user.id,
            fingerprint=review.fingerprint,
            outcome=outcome,
            note=note,
        )
    )
    transition(ctx, review, outcome)
    ctx.db.flush()
    return review


def orders(ctx, review_id):
    return list(
        ctx.db.scalars(
            ctx.query(PurchaseOrder)
            .where(PurchaseOrder.review_id == review_id)
            .order_by(PurchaseOrder.id)
        )
    )


def execute(ctx, review_id):
    review = ctx.get(Review, review_id, True)
    if review.status == "executed":
        audit(ctx, "execution.duplicate", review.id)
        return orders(ctx, review.id)
    plan = require(ctx, review, "approved")
    approval = decision(ctx, review)
    if (
        not approval
        or approval.outcome != "approved"
        or approval.fingerprint != binding(plan)
    ):
        raise Conflict("Exact approval required.")
    offers = {o["line"]: o for o in plan.snapshot["offers"]}
    result = []
    for bill in plan.result["bill"]["orders"]:
        lead = max(offers[item["line"]]["lead"] for item in bill["lines"])
        order = PurchaseOrder(
            org_id=ctx.org,
            actor=ctx.user.id,
            review_id=review.id,
            supplier_id=bill["supplier"],
            quote_id=bill["quote"],
            number=f"PO-{ctx.org}-{plan.id}-{bill['supplier']}",
            expected=date.today() + timedelta(days=lead),
            status="issued",
            bill=bill,
        )
        ctx.db.add(order)
        ctx.db.flush()
        for item in bill["lines"]:
            product = ctx.get(Product, item["product"], True)
            line = ctx.get(Line, item["line"], True)
            if line.allocated + item["packs"] > line.available:
                raise Conflict("Insufficient remaining supplier packs.")
            line.allocated += item["packs"]
            adjust(ctx, order, product, item["units"])
            ctx.db.add(
                OrderLine(
                    org_id=ctx.org,
                    order_id=order.id,
                    line_id=line.id,
                    product_id=product.id,
                    units=item["units"],
                )
            )
        audit(
            ctx,
            "order.issued",
            order.id,
            review=review.id,
            plan=plan.id,
            after="issued",
            total=bill["landed"],
        )
        result.append(order)
    transition(ctx, review, "executed")
    ctx.db.flush()
    return result


def adjust(ctx, order, product, delta, received=0):
    audit(
        ctx,
        "commitment.changed",
        product.id,
        order=order.id,
        before=product.committed,
        after=product.committed + delta,
        physical_before=product.on_hand,
        physical_after=product.on_hand + received,
    )
    product.committed += delta
    product.on_hand += received
    if received:
        ctx.db.add(
            Movement(
                org_id=ctx.org,
                actor=ctx.user.id,
                product_id=product.id,
                reason="goods_receipt",
                delta=received,
                inbound_delta=0,
                reserved_delta=0,
            )
        )


def lines(ctx, order):
    return list(
        ctx.db.scalars(
            ctx.query(OrderLine)
            .where(OrderLine.order_id == order.id)
            .order_by(OrderLine.id)
        )
    )


def fulfill(ctx, order_id, receipt=None):
    order = ctx.get(PurchaseOrder, order_id, True)
    if order.status != "issued" and not (receipt and order.status == "partial"):
        raise Conflict("Order cannot be cancelled or received in its current state.")
    rows = lines(ctx, order)
    if receipt and not receipt.keys() <= {r.line_id for r in rows}:
        raise Conflict("Use quotation line IDs from this order.")
    packs = {item["line"]: item["packs"] for item in order.bill["lines"]}
    for row in rows:
        product = ctx.get(Product, row.product_id, True)
        if receipt is None:
            ctx.get(Line, row.line_id, True).allocated -= packs[row.line_id]
            adjust(ctx, order, product, -row.units)
        elif row.line_id in receipt:
            count = receipt[row.line_id]
            if count > row.units - row.received or product.on_hand + count > 2147483647:
                raise Conflict(
                    "Receipt exceeds outstanding quantity or stock capacity."
                )
            row.received += count
            adjust(ctx, order, product, -count, count)
    status = (
        "cancelled"
        if receipt is None
        else "received"
        if all(r.units == r.received for r in rows)
        else "partial"
    )
    audit(
        ctx,
        "order." + status,
        order.id,
        before=order.status,
        after=status,
        receipt=receipt,
    )
    order.status = status
    return order
