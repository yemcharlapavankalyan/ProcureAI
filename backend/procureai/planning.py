"""Freeze business inputs, build a pure problem and preserve audit evidence."""

from copy import deepcopy
from dataclasses import asdict
from datetime import date
from typing import Annotated

from fastapi import HTTPException
from pydantic import Field, StrictBool, StrictInt, model_validator
from sqlalchemy import select

from .access import Input
from .commercial import POLICY, Offer, scaled
from .inventory import shortage_rows
from .matching import convert
from .models import Line, Product, Quote, Supplier
from .optimizer import Limits, Need, Problem, solve
from .validation import validate

Paise = Annotated[StrictInt, Field(ge=0, le=99999999999999)]
Id = Annotated[StrictInt, Field(ge=1, le=2147483647)]
Priority = Annotated[StrictInt, Field(ge=1, le=3)]
Percent = Annotated[StrictInt, Field(ge=0, le=100)]
Key = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,9}$")]


class Parameters(Input):
    budget_paise: Paise
    net_requirements: dict[Key, Annotated[StrictInt, Field(gt=0, le=10**11)]] = Field(
        default_factory=dict, max_length=16, exclude_if=lambda value: not value
    )
    blocked_suppliers: list[Id] = Field(
        default_factory=list, max_length=32, exclude_if=lambda value: not value
    )
    product_ids: list[Id] = Field(min_length=1, max_length=16)
    deadline: date
    priorities: dict[Key, Priority] = Field(default_factory=dict, max_length=16)
    horizon: Annotated[StrictInt, Field(ge=1, le=90)] = 7
    window: Annotated[StrictInt, Field(ge=1, le=365)] = 7
    excess_pct: Percent = 100
    require_full: StrictBool = False

    @model_validator(mode="after")
    def unique_products(self):
        if len(set(self.product_ids)) != len(self.product_ids) or not set(
            map(int, self.priorities.keys() | self.net_requirements.keys())
        ) <= set(self.product_ids):
            raise ValueError("Unknown or duplicate product")
        return self


class Changes(Input):
    budget_paise: Paise | None = None
    deadline: date | None = None
    blocked: list[Id] = Field(default_factory=list, max_length=32)
    priorities: dict[Key, Priority] = Field(default_factory=dict, max_length=16)
    requirements: dict[Key, Annotated[StrictInt, Field(ge=0, le=10**11)]] = Field(
        default_factory=dict, max_length=16
    )
    prices: dict[Key, Annotated[Paise, Field(gt=0)]] = Field(
        default_factory=dict, max_length=32
    )
    minimums: dict[Key, Paise] = Field(default_factory=dict, max_length=32)
    freight: dict[Key, Paise] = Field(default_factory=dict, max_length=32)
    excess_pct: Percent | None = None
    require_full: StrictBool | None = None


def commercial_offer(line, q):
    unit, pack = convert(line.size, line.unit)
    return Offer(
        line.org_id,
        line.id,
        q.id,
        q.supplier_id,
        line.product_id,
        pack,
        unit,
        scaled(line.price),
        line.available - (line.allocated or 0) if line.available is not None else None,
        line.moq,
        line.lead_days,
        q.issued.isoformat(),
        q.valid_until.isoformat(),
        scaled(line.gst),
        scaled(line.discount),
        q.gst_inclusive,
        scaled(q.freight),
        scaled(q.handling),
        scaled(q.minimum_order),
        q.terms,
    )


def capture(ctx, params):
    today = date.today().isoformat()
    products = {
        p.id: p
        for p in ctx.db.scalars(
            ctx.query(Product).where(Product.active, Product.id.in_(params.product_ids))
        )
    }
    if len(products) != len(params.product_ids):
        raise HTTPException(404)
    inventory = []
    for r in sorted(
        shortage_rows(ctx, params.window, params.horizon, params.product_ids),
        key=lambda x: x["product_id"],
    ):
        pk = r["product_id"]
        if pk in products:
            product = products[pk]
            if str(pk) in params.net_requirements:
                r = {
                    **r,
                    "calculated_gap": r["shortage"],
                    "shortage": params.net_requirements[str(pk)],
                    "source": "explicit_net_requirement",
                }
            priority = params.priorities.get(
                str(pk),
                3
                if r["priority"] == "critical"
                else 2
                if r["priority"] == "high"
                else 1,
            )
            inventory.append(
                {
                    **r,
                    "on_hand": product.on_hand,
                    "reserved": product.reserved,
                    "weight_tier": priority,
                }
            )
    stmt = (
        select(Line, Quote, Supplier)
        .join(Quote, Line.quote_id == Quote.id)
        .join(Supplier, Quote.supplier_id == Supplier.id)
        .where(
            Line.org_id == ctx.org,
            Quote.org_id == ctx.org,
            Supplier.org_id == ctx.org,
            Line.product_id.in_(params.product_ids),
        )
        .order_by(Line.id)
        .limit(33)
    )
    inputs = []
    sources = []
    for line, q, s in ctx.db.execute(stmt):
        inputs.append(asdict(commercial_offer(line, q)))
        sources.append(
            {
                "line": line.id,
                "supplier": s.name,
                "reference": q.reference,
                "size": str(line.size),
                "unit": line.unit,
                "evidence": line.evidence,
            }
        )
    if not set(params.blocked_suppliers) <= {o["supplier"] for o in inputs}:
        raise HTTPException(422)
    if len(inputs) > 32:
        raise HTTPException(413)
    return {
        "org": ctx.org,
        "today": today,
        "policy": POLICY,
        "parameters": params.model_dump(mode="json"),
        "inventory": inventory,
        "offers": inputs,
        "sources": sources,
        "blocked": params.blocked_suppliers,
    }


def simulate(snapshot, changes):
    trial = deepcopy(snapshot)
    products = {str(r["product_id"]) for r in trial["inventory"]}
    lines = {str(o["line"]) for o in trial["offers"]}
    quotes = {str(o["quote"]) for o in trial["offers"]}
    suppliers = {o["supplier"] for o in trial["offers"]}
    if not (
        set(changes.blocked) <= suppliers
        and changes.priorities.keys() <= products
        and changes.requirements.keys() <= products
        and changes.prices.keys() <= lines
        and changes.minimums.keys() <= quotes
        and changes.freight.keys() <= quotes
    ):
        raise HTTPException(422)
    if "blocked" in changes.model_fields_set:
        trial["blocked"] = changes.blocked
    values = changes.model_dump(mode="json", exclude_none=True, exclude_unset=True)
    for key in ("budget_paise", "deadline", "require_full", "excess_pct"):
        if key in values:
            trial["parameters"][key] = values[key]
    if trial["parameters"]["deadline"] < trial["today"]:
        raise HTTPException(422)
    for r in trial["inventory"]:
        pk = str(r["product_id"])
        if pk in changes.priorities:
            r["weight_tier"] = changes.priorities[pk]
            trial["parameters"]["priorities"][pk] = changes.priorities[pk]
        if pk in changes.requirements:
            r["shortage"] = changes.requirements[pk]
            r["source"] = "scenario_gap"
    for o in trial["offers"]:
        o["price"] = changes.prices.get(str(o["line"]), o["price"])
        o["minimum"] = changes.minimums.get(str(o["quote"]), o["minimum"])
        o["freight"] = changes.freight.get(str(o["quote"]), o["freight"])
    return trial


def problem(snapshot):
    params = snapshot["parameters"]
    org = snapshot["org"]
    return Problem(
        org,
        [
            Need(org, r["product_id"], r["unit"], r["shortage"], r["weight_tier"])
            for r in snapshot["inventory"]
        ],
        [Offer(**o) for o in snapshot["offers"]],
        snapshot["today"],
        params["deadline"],
        params["budget_paise"],
        tuple(snapshot["blocked"]),
        params["excess_pct"],
        params["require_full"],
    )


def evaluate(snapshot, solver=None):
    p = problem(snapshot)
    config = Limits()
    result = (solver or solve)(p, config)
    check = validate(p, result)
    if not check["valid"]:
        return {
            "status": "rejected",
            "validation": check,
            "selection": [],
            "solver_status": result.get("status", "invalid")
            if isinstance(result, dict)
            else "invalid",
            "config": {"solver": "pack-bnb-v1", **asdict(config)},
        }
    result["validation"] = check
    result["config"] = {"solver": "pack-bnb-v1", **asdict(config)}
    choices = []
    for row in result["selection"]:
        options = [o for o in p.offers if o.product == row["product"]]
        chosen = next(o for o in options if o.line == row["line"])
        need = next(n for n in p.needs if n.product == chosen.product)
        choices.append(
            {
                **row,
                "gap": need.gap,
                "priority": need.priority,
                "pack_size": chosen.pack,
                "moq": chosen.moq,
                "available": chosen.available,
                "lead_days": chosen.lead,
                "order_goods_minimum": chosen.minimum,
                "standalone_pack_floor": max(
                    chosen.moq, (need.gap + chosen.pack - 1) // chosen.pack
                ),
                "goods_paise": next(
                    line["goods"]
                    for order in result["bill"]["orders"]
                    for line in order["lines"]
                    if line["line"] == chosen.line
                ),
                "supplier_fees_paise": chosen.freight + chosen.handling,
                "alternative_lines": [o.line for o in options if o != chosen],
                "basis": "priority_fill_then_landed_cost_then_surplus",
                "proof": result["status"],
            }
        )
    result["explanations"] = choices
    if result["status"] == "infeasible":
        result["reason"] = (
            "no_eligible_offers"
            if len(result["excluded"]) == len(p.offers)
            else "budget_or_constraints"
        )
    return result


def compare_results(a, b, overrides):
    def summary(result):
        return {
            "status": result["status"],
            "cost": result["bill"]["totals"]["landed"],
            "remaining": result["validation"]["remaining"],
            "suppliers": sorted({row["supplier"] for row in result["selection"]}),
            "coverage": result["validation"]["coverage"],
        }

    before, after = summary(a), summary(b)
    return {
        "original": before,
        "simulated": after,
        "cost_delta": after["cost"] - before["cost"],
        "remaining_delta": after["remaining"] - before["remaining"],
        "quantity_deltas": [
            {
                "product": x["product"],
                "units": y["ordered"] - x["ordered"],
                "fulfilled": y["fulfilled"] - x["fulfilled"],
                "unfulfilled": y["unfulfilled"] - x["unfulfilled"],
            }
            for x, y in zip(before["coverage"], after["coverage"], strict=True)
        ],
        "added_suppliers": sorted(set(after["suppliers"]) - set(before["suppliers"])),
        "removed_suppliers": sorted(set(before["suppliers"]) - set(after["suppliers"])),
        "constraints": overrides,
    }
