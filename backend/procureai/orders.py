"""Human-only commands. Agent tools import only the read projections."""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictInt, model_validator
from sqlalchemy.exc import SQLAlchemyError

from . import lifecycle as life
from .access import Input, Owner, Read, digest, writer
from .models import Audit, Command, Plan, PurchaseOrder, Review
from .observability import request_id
from .planning import Id
from .proposals import Replay
from .routes import ErrorDetail, ErrorResponse

router = APIRouter(prefix="/api/v1", tags=["Human procurement"])
ReviewStatus = Literal[
    "pending", "approved", "rejected", "executed", "expired", "stale"
]
OrderStatus = Literal["issued", "partial", "received", "cancelled"]
Note = Annotated[str, Field(min_length=1, max_length=500)]


class Submission(Input):
    version: Id


class Approval(Input):
    comment: Note | None = None


class Rejection(Input):
    reason: Note


class Quantity(Input):
    line_id: Id
    units: Annotated[StrictInt, Field(gt=0, le=2147483647)]


class Receipt(Input):
    lines: list[Quantity] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def unique(self):
        if len({r.line_id for r in self.lines}) != len(self.lines):
            raise ValueError("Duplicate receipt line")
        return self


class DecisionView(BaseModel):
    actor: int
    outcome: Literal["approved", "rejected"]
    created: datetime
    note: str | None
    fingerprint: str


class ReviewView(BaseModel):
    id: int
    org_id: int
    plan_id: int
    request_id: int
    version: int
    status: ReviewStatus
    fingerprint: str
    actor: int
    created: datetime
    expires: date
    total: int
    policy: str
    selection: list[dict]
    decision: DecisionView | None


class Balance(BaseModel):
    line_id: int
    product_id: int
    units: int
    received: int
    outstanding: int


class OrderView(BaseModel):
    id: int
    org_id: int
    number: str
    supplier_id: int
    quote_id: int
    actor: int
    review_id: int
    plan_id: int
    version: int
    request_id: int
    expected: date
    created: datetime
    status: OrderStatus
    bill: dict
    lines: list[Balance]


class Evidence(BaseModel):
    review: ReviewView
    orders: list[OrderView]


class Event(BaseModel):
    id: int
    org_id: int
    actor: int
    target: int
    action: str
    created: datetime
    changes: dict | None
    correlation: str | None


def review_view(ctx, row):
    decision = life.decision(ctx, row)
    state = life.effective(ctx, row, ctx.get(Plan, row.plan_id))
    return ReviewView(
        **{**vars(row), "status": state},
        decision=DecisionView.model_validate(decision, from_attributes=True)
        if decision
        else None,
    )


def order_view(ctx, row):
    review = ctx.get(Review, row.review_id)
    lines = [
        Balance(
            **vars(r),
            outstanding=0 if row.status == "cancelled" else r.units - r.received,
        )
        for r in life.lines(ctx, row)
    ]
    return OrderView(
        **vars(row),
        plan_id=review.plan_id,
        version=review.version,
        request_id=review.request_id,
        lines=lines,
    )


def evidence(ctx, review):
    return Evidence(
        review=review_view(ctx, review),
        orders=[order_view(ctx, r) for r in life.orders(ctx, review.id)],
    )


def failure(message, status=409):
    error = ErrorDetail(
        code={403: "FORBIDDEN", 409: "INVALID_TRANSITION", 503: "RETRY_TRANSACTION"}[
            status
        ],
        message=message,
        request_id=request_id.get(),
    )
    return JSONResponse(ErrorResponse(error=error).model_dump(), status_code=status)


def command(ctx, key, action, pk, body, fn):
    if (
        ctx.db.info["settings"].demo_mode
        and action in {"approve", "reject"}
        and (getattr(body, "comment", None) or getattr(body, "reason", None))
        not in {None, "Synthetic review"}
    ):
        raise HTTPException(422)
    if ctx.user.role == "viewer" or (action != "submit" and ctx.user.role != "owner"):
        life.audit(ctx, "authorization.denied", pk, operation=action)
        return failure(
            "Owner required for fulfillment and decisions. Editors may submit.", 403
        )
    try:
        writer(ctx)
    except HTTPException as exc:
        if exc.status_code != 403:
            raise
        life.audit(ctx, "authorization.denied", pk, operation=action)
        return failure("Access revoked.", 403)
    if not ctx.user.active or (
        ctx.user.role != "owner"
        and not (action == "submit" and ctx.user.role == "editor")
    ):
        life.audit(ctx, "authorization.denied", pk, operation=action)
        return failure("Access revoked.", 403)
    hashed = digest(key)
    signature = life.fingerprint(
        action, pk, body.model_dump(mode="json") if body else None
    )
    if action == "execute":
        life.audit(ctx, "execution.attempt", pk)
    prior = ctx.db.scalar(
        ctx.query(Command).where(Command.actor == ctx.user.id, Command.key == hashed)
    )
    if prior:
        if signature != prior.fingerprint:
            return failure("Idempotency key already used for a different command.")
        if action == "execute":
            life.audit(ctx, "execution.duplicate", pk)
        return prior.response
    # Keep attempts and refusals, roll back every business write on failure.
    try:
        with ctx.db.begin_nested():
            result = fn()
            response = result.model_dump(mode="json")
            ctx.db.add(
                Command(
                    org_id=ctx.org,
                    actor=ctx.user.id,
                    key=hashed,
                    fingerprint=signature,
                    response=response,
                )
            )
        return result
    except life.Conflict as exc:
        if action in {"approve", "reject", "execute"}:
            row = ctx.get(Review, pk)
            status = life.effective(ctx, row, ctx.get(Plan, row.plan_id))
            if status != row.status:
                life.transition(ctx, row, status)
        if action == "submit" and str(exc).startswith("Stale proposal"):
            life.audit(ctx, "plan.stale", pk, version=body.version)
        life.audit(ctx, action + ".refused", pk, reason=str(exc))
        return failure(str(exc))
    except HTTPException:
        raise
    except (SQLAlchemyError, RuntimeError):
        life.audit(ctx, action + ".rolled_back", pk)
        return failure("Command rolled back. Retry with the same key.", 503)


@router.post("/plans/{pk}/submit")
def submit(pk: int, body: Submission, key: Replay, ctx: Read) -> ReviewView:
    return command(
        ctx,
        key,
        "submit",
        pk,
        body,
        lambda: review_view(ctx, life.submit(ctx, pk, body.version)),
    )


@router.post("/approvals/{pk}/approve")
def approve(pk: int, body: Approval, key: Replay, ctx: Read) -> ReviewView:
    return command(
        ctx,
        key,
        "approve",
        pk,
        body,
        lambda: review_view(ctx, life.decide(ctx, pk, "approved", body.comment)),
    )


@router.post("/approvals/{pk}/reject")
def reject(pk: int, body: Rejection, key: Replay, ctx: Read) -> ReviewView:
    return command(
        ctx,
        key,
        "reject",
        pk,
        body,
        lambda: review_view(ctx, life.decide(ctx, pk, "rejected", body.reason)),
    )


@router.post("/approvals/{pk}/execute")
def execute(pk: int, key: Replay, ctx: Read) -> Evidence:
    def issue():
        life.execute(ctx, pk)
        return evidence(ctx, ctx.get(Review, pk))

    return command(ctx, key, "execute", pk, None, issue)


@router.get("/approvals")
def approvals(
    ctx: Read,
    plan_id: int | None = None,
    status: ReviewStatus | None = None,
    before: int | None = None,
) -> list[ReviewView]:
    stmt = ctx.query(Review)
    if plan_id is not None:
        stmt = stmt.where(Review.plan_id == plan_id)
    if before is not None:
        stmt = stmt.where(Review.id < before)
    if status in {"pending", "approved", "rejected", "executed"}:
        stmt = stmt.where(Review.status == status)
    results = []
    for row in ctx.db.scalars(stmt.order_by(Review.id.desc())):
        view = review_view(ctx, row)
        if status is None or view.status == status:
            results.append(view)
        if len(results) == 50:
            break
    return results


@router.get("/approvals/{pk}")
def history(pk: int, ctx: Read) -> Evidence:
    return evidence(ctx, ctx.get(Review, pk))


@router.get("/purchase-orders")
def purchase_orders(
    ctx: Read,
    supplier_id: int | None = None,
    status: OrderStatus | None = None,
    before: int | None = None,
) -> list[OrderView]:
    stmt = ctx.query(PurchaseOrder)
    if supplier_id is not None:
        stmt = stmt.where(PurchaseOrder.supplier_id == supplier_id)
    if status is not None:
        stmt = stmt.where(PurchaseOrder.status == status)
    if before is not None:
        stmt = stmt.where(PurchaseOrder.id < before)
    return [
        order_view(ctx, r)
        for r in ctx.db.scalars(stmt.order_by(PurchaseOrder.id.desc()).limit(50))
    ]


@router.get("/purchase-orders/{pk}")
def order(pk: int, ctx: Read) -> OrderView:
    return order_view(ctx, ctx.get(PurchaseOrder, pk))


@router.post("/purchase-orders/{pk}/cancel")
def cancel(pk: int, key: Replay, ctx: Read) -> OrderView:
    return command(
        ctx, key, "cancel", pk, None, lambda: order_view(ctx, life.fulfill(ctx, pk))
    )


@router.post("/purchase-orders/{pk}/receipts")
def receive(pk: int, body: Receipt, key: Replay, ctx: Read) -> OrderView:
    return command(
        ctx,
        key,
        "receive",
        pk,
        body,
        lambda: order_view(
            ctx, life.fulfill(ctx, pk, {r.line_id: r.units for r in body.lines})
        ),
    )


@router.get("/procurement-audit")
def events(
    ctx: Owner, before: int | None = None, correlation: str | None = None
) -> list[Event]:
    stmt = ctx.query(Audit).where(Audit.correlation.is_not(None))
    if before is not None:
        stmt = stmt.where(Audit.id < before)
    if correlation:
        stmt = stmt.where(Audit.correlation == correlation)
    return [
        Event.model_validate(r, from_attributes=True)
        for r in ctx.db.scalars(stmt.order_by(Audit.id.desc()).limit(100))
    ]
