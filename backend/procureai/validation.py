"""Independent feasibility checks. Never infer an optimality proof from feasibility."""

from collections import defaultdict
from datetime import date
from fractions import Fraction

from .commercial import calculate


def half_up(n, d):
    return (2 * n + d) // (2 * d)


def validate(p, result):
    try:
        return check_candidate(p, result)
    except (KeyError, TypeError, AttributeError, ValueError, ArithmeticError):
        return {
            "valid": False,
            "errors": ["malformed_solution"],
            "checked_selection": False,
        }


def check_candidate(p, result):
    needs = {n.product: n for n in p.needs}
    offers = {o.line: o for o in p.offers}
    quantities = defaultdict(int)
    orders = {}
    chosen = []
    errors = []
    seen = set()
    if result["status"] not in (
        "optimal",
        "feasible",
        "unknown",
        "infeasible",
        "no_demand",
    ):
        errors.append("invalid_status")
    if result["status"] in ("optimal", "infeasible") and result["stop"]:
        errors.append("unproven_status")
    if (result["status"] == "no_demand") != (not any(n.gap for n in p.needs)):
        errors.append("demand_status")
    reported = {
        r["line"]: r for order in result["bill"]["orders"] for r in order["lines"]
    }
    if any(n.org != p.org for n in p.needs):
        errors.append("foreign_need")
    for row in result["selection"]:
        if any(
            type(row[k]) is not int
            for k in ("line", "product", "supplier", "quote", "units")
        ):
            errors.append("invalid_identifier")
            continue
        o = offers.get(row.get("line"))
        if not o or o.org != p.org or o.product not in needs:
            errors.append("invalid_source")
            continue
        if o.line in seen:
            errors.append("duplicate_line")
            continue
        seen.add(o.line)
        count = row.get("packs")
        if type(count) is not int or count <= 0:
            errors.append("invalid_quantity")
            continue
        if any(row.get(k) != getattr(o, k) for k in ("supplier", "quote", "product")):
            errors.append("reference_mismatch")
        if any(
            v is None
            for v in (
                o.gst,
                o.discount,
                o.lead,
                o.moq,
                o.minimum,
                o.freight,
                o.handling,
                o.inclusive,
                o.available,
                o.terms,
            )
        ):
            errors.append("missing_terms")
            continue
        if o.supplier in p.blocked or not o.moq <= count <= o.available:
            errors.append("supply_limit")
        if (
            not o.issued <= p.today <= o.expires
            or o.lead
            > (date.fromisoformat(p.deadline) - date.fromisoformat(p.today)).days
        ):
            errors.append("invalid_dates")
        if o.unit != needs[o.product].unit or row.get("units") != count * o.pack:
            errors.append("conversion")
        quantities[o.product] += count * o.pack
        gross = o.price * count
        net = gross - half_up(gross * o.discount, 10000)
        tax = half_up(net * o.gst, 10000 + o.gst if o.inclusive else 10000)
        goods = net if o.inclusive else net + tax
        billed = reported.get(o.line, {})
        if (gross, gross - net, goods - tax, tax, goods) != (
            billed.get("gross"),
            billed.get("discount"),
            billed.get("taxable"),
            billed.get("gst"),
            billed.get("goods"),
        ):
            errors.append("line_cost")
        order = orders.setdefault(o.supplier, [o, 0])
        if order[0].quote != o.quote:
            errors.append("mixed_quotes")
        order[1] += goods
        chosen.append((o, count))
    total = 0
    for o, goods in orders.values():
        if goods < o.minimum:
            errors.append("supplier_minimum")
        total += goods + o.freight + o.handling
    if total > p.budget:
        errors.append("over_budget")
    coverage = []
    scores = [Fraction(0) for _ in range(3)]
    extra = Fraction(0)
    for n in p.needs:
        units = quantities[n.product]
        if units * 100 > n.gap * (100 + p.excess_pct):
            errors.append("excess_cap")
        missing = max(0, n.gap - units)
        if missing and p.require_full and chosen:
            errors.append("partial_forbidden")
        covered = min(n.gap, units)
        if n.gap:
            scores[3 - n.priority] += Fraction(covered, n.gap)
            extra += Fraction(units - covered, n.gap)
        coverage.append(
            {
                "product": n.product,
                "unit": n.unit,
                "priority": n.priority,
                "required": n.gap,
                "ordered": units,
                "fulfilled": covered,
                "unfulfilled": missing,
                "surplus": units - covered,
            }
        )
    if bool(chosen) != (result["status"] in ("optimal", "feasible")):
        errors.append("invalid_status")
    if chosen and result["objective"] != {
        "tiers": [str(x) for x in scores],
        "landed": total,
        "excess": str(extra),
    }:
        errors.append("objective")
    if not errors and (
        result["bill"] != calculate(chosen)
        or result["bill"]["totals"]["landed"] != total
    ):
        errors.append("cost_mismatch")
    return {
        "valid": not errors,
        "errors": sorted(set(errors)),
        "checked_selection": bool(chosen),
        "coverage": coverage,
        "remaining": p.budget - total,
    }
