"""Proposal endpoints. There is no approval or execution capability here."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import Field
from sqlalchemy import func, select

from .access import Context, Input, Read, Write, digest, writer
from .commercial import calculate, exclusions
from .models import (
    Line,
    Plan,
    PlanItem,
    ProcurementRequest,
    Product,
    Quote,
    Scenario,
    User,
)
from .planning import (
    Changes,
    Id,
    Parameters,
    capture,
    commercial_offer,
    compare_results,
    evaluate,
    simulate,
)

router = APIRouter(prefix="/api/v1", tags=["Procurement proposals"])
Replay = Annotated[
    str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_-]{8,80}$")
]


class PurchaseLine(Input):
    line_id: Id
    packs: Id


class Basket(Input):
    deadline: date
    items: list[PurchaseLine] = Field(min_length=1, max_length=32)


@router.post("/landed-cost")
def landed(data: Basket, ctx: Write):
    selected = []
    for entry in data.items:
        line = ctx.get(Line, entry.line_id)
        q = ctx.get(Quote, line.quote_id)
        o = commercial_offer(line, q)
        if exclusions(o, date.today().isoformat(), data.deadline.isoformat(), ()):
            raise HTTPException(422)
        product = ctx.get(Product, o.product)
        if not product.active or product.unit != o.unit:
            raise HTTPException(422)
        selected.append((o, entry.packs))
    try:
        return calculate(selected)
    except ValueError:
        raise HTTPException(422) from None


def previously(ctx, model, key, *conditions):
    return ctx.db.scalar(
        ctx.query(model).where(
            model.actor == ctx.user.id, model.key == digest(key), *conditions
        )
    )


@router.post("/procurement-requests")
def create_request(data: Parameters, ctx: Write, key: Replay):
    params = data.model_dump(mode="json")
    row = previously(ctx, ProcurementRequest, key)
    if row and row.parameters != params:
        raise HTTPException(409)
    if not row:
        if data.deadline < date.today():
            raise HTTPException(422)
        capture(ctx, data)
        row = ProcurementRequest(
            org_id=ctx.org, key=digest(key), actor=ctx.user.id, parameters=params
        )
        ctx.db.add(row)
        ctx.db.flush()
        ctx.record("procurement.requested", row.id)
    return {"id": row.id, "parameters": row.parameters, "created": row.created}


def stale(ctx, snapshot):
    try:
        return capture(ctx, Parameters(**snapshot["parameters"])) != snapshot
    except HTTPException as exc:
        if exc.status_code in (404, 413, 422):
            return True
        raise


def present(ctx, row):
    return {
        "id": row.id,
        "request_id": row.request_id,
        "version": row.version,
        "created": row.created,
        "kind": "proposal" if row.result["selection"] else "diagnostic",
        "stale": stale(ctx, row.snapshot),
        "snapshot": row.snapshot,
        "result": row.result,
    }


def reauthorize(session, user_id, org):
    user = session.scalar(
        select(User).where(User.id == user_id, User.org_id == org, User.active)
    )
    if not user:
        raise HTTPException(401)
    return writer(Context(session, user))


@router.post("/procurement-requests/{pk}/plans")
def generate(pk: int, key: Replay, ctx: Write, request: Request):
    original = ctx.get(ProcurementRequest, pk)
    existing = previously(ctx, Plan, key, Plan.request_id == pk)
    if existing:
        return present(ctx, existing)
    params = Parameters(**original.parameters)
    if params.deadline < date.today():
        raise HTTPException(409)
    snapshot = capture(ctx, params)
    actor, org = ctx.user.id, ctx.org
    ctx.db.commit()
    request.state.meter.resource("optimize")
    result = evaluate(snapshot)
    with request.app.state.db.sessions.begin() as session:
        session.info["credential"] = request.state.credential
        current = reauthorize(session, actor, org)
        existing = previously(current, Plan, key, Plan.request_id == pk)
        if existing:
            return present(current, existing)
        if stale(current, snapshot):
            raise HTTPException(409)
        version = (
            session.scalar(
                select(func.max(Plan.version)).where(
                    Plan.org_id == org, Plan.request_id == pk
                )
            )
            or 0
        )
        row = Plan(
            org_id=org,
            actor=actor,
            key=digest(key),
            request_id=pk,
            version=version + 1,
            snapshot=snapshot,
            result=result,
        )
        session.add(row)
        session.flush()
        for allocation in result["selection"]:
            session.add(
                PlanItem(
                    org_id=org,
                    plan_id=row.id,
                    line_id=allocation["line"],
                    product_id=allocation["product"],
                    supplier_id=allocation["supplier"],
                    packs=allocation["packs"],
                )
            )
        current.record("plan." + result["status"], row.id)
        return present(current, row)


@router.get("/plans/{pk}")
def retrieve(pk: int, ctx: Read):
    return present(ctx, ctx.get(Plan, pk))


@router.get("/plans/{pk}/validation")
def validation(pk: int, ctx: Read):
    row = ctx.get(Plan, pk)
    return {"stale": stale(ctx, row.snapshot), **row.result["validation"]}


@router.get("/plans/{pk}/costs")
def costs(pk: int, ctx: Read):
    row = ctx.get(Plan, pk)
    if not row.result["validation"]["valid"]:
        raise HTTPException(409)
    return row.result["bill"]


def show_scenario(row):
    return {
        "id": row.id,
        "kind": "simulation",
        "plan_id": row.plan_id,
        "created": row.created,
        "comparison": row.comparison,
        "snapshot": row.snapshot,
        "result": row.result,
    }


def replay_scenario(ctx, pk, key, overrides):
    replay = previously(ctx, Scenario, key, Scenario.plan_id == pk)
    if replay and replay.overrides != overrides:
        raise HTTPException(409)
    return replay


@router.post("/plans/{pk}/simulations")
def scenario(pk: int, data: Changes, ctx: Write, request: Request, key: Replay):
    baseline = ctx.get(Plan, pk)
    if not baseline.result["validation"]["valid"]:
        raise HTTPException(409)
    overrides = data.model_dump(mode="json", exclude_unset=True, exclude_none=True)
    if not overrides:
        raise HTTPException(422)
    existing = replay_scenario(ctx, pk, key, overrides)
    if existing:
        return show_scenario(existing)
    trial = simulate(baseline.snapshot, data)
    actor, org = ctx.user.id, ctx.org
    ctx.db.commit()
    request.state.meter.resource("optimize")
    result = evaluate(trial)
    with request.app.state.db.sessions.begin() as session:
        session.info["credential"] = request.state.credential
        current = reauthorize(session, actor, org)
        existing = replay_scenario(current, pk, key, overrides)
        if existing:
            return show_scenario(existing)
        comparison = (
            compare_results(baseline.result, result, overrides)
            if result["validation"]["valid"]
            else {}
        )
        row = Scenario(
            org_id=org,
            actor=actor,
            key=digest(key),
            plan_id=pk,
            overrides=overrides,
            snapshot=trial,
            result=result,
            comparison=comparison,
        )
        session.add(row)
        session.flush()
        current.record("scenario." + result["status"], row.id)
        return show_scenario(row)


@router.get("/simulations/{pk}")
def get_scenario(pk: int, ctx: Read):
    return show_scenario(ctx.get(Scenario, pk))


@router.get("/simulations/{pk}/comparison")
def get_comparison(pk: int, ctx: Read):
    return ctx.get(Scenario, pk).comparison
