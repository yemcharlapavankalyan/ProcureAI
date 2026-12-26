"""Fixed dispatch. Only server code creates context, replay keys and tool routes."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from time import monotonic

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder

from . import documents, inventory, proposals, supply
from .access import Context, digest, valid, writer
from .commercial import scaled
from .intent import Intent
from .matching import convert, normalize
from .models import Supplier, ToolCall, User
from .planning import Changes, Parameters

TOOLS = {
    "plan_status": "read_review",
    "order_status": "read_order",
    "approval_help": "approval_guidance",
    "inventory": "search_inventory",
    "detail": "product_details",
    "shortages": "detect_shortages",
    "demand": "historical_demand",
    "suppliers": "find_suppliers",
    "compare": "compare_quotations",
    "quote": "get_quote",
    "document": "document_evidence",
    "recommendations": "recommendations",
    "cost": "landed_cost",
    "plan": "create_request",
    "explain": "get_proposal",
    "validation": "validation",
    "simulate": "simulate",
    "comparison": "compare_scenarios",
    "help": "capabilities",
}
WRITES = {"landed_cost", "create_request", "generate_proposal", "simulate"}
ALLOWED = set(TOOLS.values()) | {"generate_proposal", "resolve_references"}


class Clarify(Exception):
    pass


def resolve(ctx, i: Intent):
    if i.action not in TOOLS:
        raise Clarify("unsupported")
    if i.ambiguous:
        raise Clarify("conflict")
    if (
        i.action
        in {
            "plan_status",
            "order_status",
            "quote",
            "document",
            "explain",
            "validation",
            "simulate",
            "comparison",
        }
        and not i.reference
    ):
        raise Clarify("reference")
    if (
        i.action in {"plan", "cost"}
        and not i.deadline
        or i.deadline
        and i.deadline < date.today()
    ):
        raise Clarify("deadline")
    if (i.action == "plan" or i.action == "simulate" and i.budget is not None) and (
        i.budget is None or not i.currency
    ):
        raise Clarify("budget")
    if i.action == "cost" and not i.items:
        raise Clarify("packs")
    if i.action in {"plan", "detail", "demand", "compare"} and not i.products:
        raise Clarify("product")
    if len(i.products) > 1 and i.action not in {
        "plan",
        "simulate",
        "inventory",
        "shortages",
    }:
        raise Clarify("product")
    rows = []
    priorities = {}
    amounts = {}
    if i.products:
        catalog = list(ctx.db.scalars(inventory.active(ctx).limit(2001)))
        if len(catalog) > 2000:
            raise Clarify("catalog_limit")
        for product in i.products:
            term = normalize(product.name)
            matches = [p for p in catalog if p.sku == product.name.upper()] or [
                p
                for p in catalog
                if term and term in {normalize(n) for n in [p.name, *p.aliases]}
            ]
            if len(matches) != 1 or matches[0].id in rows:
                raise Clarify("product")
            p = matches[0]
            rows.append(p.id)
            if product.priority:
                priorities[str(p.id)] = product.priority
            if product.quantity or product.unit:
                if not product.quantity or not product.unit:
                    raise Clarify("quantity")
                try:
                    if product.unit == "pack":
                        if p.pack_size <= 1 or Decimal(product.quantity) % 1:
                            raise Clarify("packs")
                        unit, count = p.unit, int(product.quantity) * p.pack_size
                    else:
                        unit, count = convert(Decimal(product.quantity), product.unit)
                    if unit != p.unit or count > 10**11:
                        raise Clarify("quantity")
                    amounts[str(p.id)] = count
                except ValueError:
                    raise Clarify("quantity") from None
    blocked = []
    supplier_id = None
    if i.avoid or i.supplier:
        if i.avoid and i.supplier:
            raise Clarify("supplier")
        suppliers = [
            s.id
            for s in ctx.db.scalars(ctx.query(Supplier))
            if normalize(s.name) == normalize(i.avoid or i.supplier)
        ]
        if len(suppliers) != 1:
            raise Clarify("supplier")
        supplier_id = suppliers[0]
        if i.action in {"plan", "simulate"}:
            if i.action == "simulate":
                ids = {
                    o["supplier"]
                    for o in proposals.retrieve(i.reference, ctx)["snapshot"]["offers"]
                }
            else:
                ids = {
                    s.id for line, _, s in supply.offers(ctx) if line.product_id in rows
                }
            if supplier_id not in ids:
                raise Clarify("supplier")
            blocked = sorted(ids - {supplier_id}) if i.supplier else [supplier_id]
        elif i.action not in {"suppliers", "compare"} or i.avoid:
            raise Clarify("supplier")
    args = {
        k: v
        for k, v in {
            "budget_paise": scaled(Decimal(i.budget)) if i.budget else None,
            "deadline": i.deadline,
            "require_full": i.require_full,
            "excess_pct": i.excess_pct,
        }.items()
        if v is not None
    }
    if priorities:
        args["priorities"] = priorities
    if i.action == "plan":
        return Parameters(
            **args,
            product_ids=rows,
            net_requirements=amounts,
            blocked_suppliers=blocked,
        ).model_dump(mode="json")
    if i.action == "simulate":
        if amounts:
            args["requirements"] = amounts
        if i.avoid or i.supplier:
            args["blocked"] = blocked
        if not args:
            raise Clarify("scenario")
        return Changes(**args).model_dump(mode="json", exclude_unset=True)
    return {"products": rows, "supplier": supplier_id}


@dataclass
class Registry:
    request: object
    org: int
    actor: int
    run_id: int

    @property
    def sessions(self):
        return self.request.app.state.db.sessions

    def call(self, tool, intent, args=None):
        if tool not in ALLOWED:
            raise HTTPException(403)
        start = monotonic()
        status = "error"
        try:
            with self.sessions.begin() as session:
                user = session.get(User, self.actor)
                expected = self.request.state.credential
                session.info["credential"] = expected
                if (
                    not user
                    or user.org_id != self.org
                    or not valid(user, session.info["settings"], expected)
                ):
                    raise HTTPException(401)
                ctx = Context(session, user)
                if (
                    tool in WRITES
                    or tool == "resolve_references"
                    and TOOLS.get(intent.action) in WRITES
                ):
                    writer(ctx)
                data = self.dispatch(tool, intent, args, ctx)
                answer = jsonable_encoder(data)
                status = "ok"
                return answer
        except Clarify:
            status = "clarification"
            raise
        finally:
            elapsed = round(1000 * (monotonic() - start))
            with self.sessions.begin() as log:
                log.add(
                    ToolCall(
                        org_id=self.org,
                        run_id=self.run_id,
                        tool=tool,
                        status=status,
                        elapsed_ms=elapsed,
                    )
                )

    def dispatch(self, tool, i, args, ctx):
        key = digest(f"agent:{self.org}:{self.actor}:{self.run_id}:{tool}")
        if tool == "resolve_references":
            return resolve(ctx, i)
        if tool == "approval_guidance":
            return {"owner_required": True, "agent_authority": False}
        if tool == "read_review":
            from .lifecycle import current, effective
            from .models import Plan, Review

            plan = ctx.get(Plan, i.reference)
            review = ctx.db.scalar(ctx.query(Review).where(Review.plan_id == plan.id))
            status = (
                effective(ctx, review, plan)
                if review
                else ("draft" if current(ctx, plan) else "stale")
            )
            return {
                "plan_id": plan.id,
                "version": plan.version,
                "status": status,
                "approval_id": review.id if review else None,
            }
        if tool == "read_order":
            from .orders import order

            return order(i.reference, ctx)
        if tool == "create_request":
            return proposals.create_request(Parameters(**args), ctx, key)
        if tool == "generate_proposal":
            return proposals.generate(args["id"], key, ctx, self.request)
        if tool == "simulate":
            return proposals.scenario(
                i.reference, Changes(**args), ctx, self.request, key
            )
        if tool == "validation":
            return proposals.validation(i.reference, ctx)
        if tool == "get_proposal":
            return proposals.retrieve(i.reference, ctx)
        if tool == "compare_scenarios":
            return proposals.get_comparison(i.reference, ctx)
        if tool == "landed_cost":
            return proposals.landed(
                proposals.Basket(deadline=i.deadline, items=i.items), ctx
            )
        if tool == "document_evidence":
            return documents.status(i.reference, ctx)
        if tool == "get_quote":
            return supply.quote_view(i.reference, ctx)
        if tool == "recommendations":
            return supply.recommendations(ctx)[:100]
        ids = args["products"]
        if tool == "search_inventory":
            return (
                [inventory.detail(pk, ctx) for pk in ids]
                if ids
                else inventory.inventory(ctx)
            )
        if tool == "product_details":
            return inventory.detail(ids[0], ctx)
        if tool == "detect_shortages":
            return inventory.shortage_rows(ctx, 7, 7, ids or None)[:100]
        if tool == "historical_demand":
            return inventory.sales_history(ids[0], ctx)
        if tool == "find_suppliers":
            return (
                [ctx.get(Supplier, args["supplier"])]
                if args["supplier"]
                else supply.suppliers(ctx)[:100]
            )
        if tool == "compare_quotations":
            rows = supply.compare(ids[0], ctx)
            if args["supplier"]:
                name = ctx.get(Supplier, args["supplier"]).name
                rows = [r for r in rows if r["supplier"] == name]
            return rows[:100]
        if tool == "capabilities":
            return sorted(TOOLS)
        raise HTTPException(403)
