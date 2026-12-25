"""Prototype INR policy. All monetary integers are paise, rates are basis points."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from itertools import groupby

POLICY = "inr-cash-v1"


@dataclass(frozen=True)
class Offer:
    org: int
    line: int
    quote: int
    supplier: int
    product: int | None
    pack: int
    unit: str
    price: int
    available: int | None
    moq: int | None
    lead: int | None
    issued: str
    expires: str
    gst: int | None
    discount: int | None
    inclusive: bool | None
    freight: int | None
    handling: int | None
    minimum: int | None
    terms: str | None


def scaled(value: Decimal | None):
    if value is None:
        return None
    amount = value * 100
    if amount != int(amount):
        raise ValueError("Unsupported precision")
    return int(amount)


def exclusions(o: Offer, today: str, deadline: str, blocked):
    from datetime import date

    reasons = []
    if o.product is None:
        reasons.append("unmatched")
    if o.supplier in blocked:
        reasons.append("supplier_unavailable")
    if not o.issued <= today <= o.expires:
        reasons.append("expired" if today > o.expires else "not_yet_valid")
    if (
        o.lead is not None
        and o.lead > (date.fromisoformat(deadline) - date.fromisoformat(today)).days
    ):
        reasons.append("late_delivery")
    for key in (
        "gst",
        "discount",
        "moq",
        "available",
        "lead",
        "inclusive",
        "freight",
        "minimum",
        "handling",
        "terms",
    ):
        if getattr(o, key) is None:
            reasons.append("missing_" + key)
    if o.available is not None and o.moq and o.available < o.moq:
        reasons.append("availability_below_moq")
    return reasons


def rounded(value):
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def amounts(o: Offer, packs: int):
    if any(v is None for v in (o.gst, o.discount, o.inclusive)):
        raise ValueError("Unknown pricing terms")
    with localcontext() as ctx:
        ctx.prec = 48
        gross = o.price * packs
        discount = rounded(Decimal(gross) * o.discount / 10000)
        net = gross - discount
        gst = rounded(Decimal(net) * o.gst / (10000 + o.gst if o.inclusive else 10000))
        base = net - gst if o.inclusive else net
        return {
            "gross": gross,
            "discount": discount,
            "taxable": base,
            "gst": gst,
            "goods": base + gst,
        }


def allocate(charge, lines):
    # Hamilton allocation, stable ties by line ID. All-zero orders share equally.
    total = sum(r["goods"] for r in lines)
    weights = [r["goods"] if total else 1 for r in lines]
    denom = sum(weights)
    parts = [divmod(charge * w, denom) for w in weights]
    shares = [q for q, _ in parts]
    for i in sorted(range(len(lines)), key=lambda i: (-parts[i][1], lines[i]["line"]))[
        : charge - sum(shares)
    ]:
        shares[i] += 1
    return shares


def calculate(selected):
    """Price selected (offer, pack count) pairs. Callers verify date and scope."""
    orders = []
    seen = set()
    ordered = sorted(selected, key=lambda pair: (pair[0].supplier, pair[0].line))
    for supplier, group in groupby(ordered, key=lambda pair: pair[0].supplier):
        pairs = list(group)
        first = pairs[0][0]
        charges = (first.quote, first.freight, first.handling, first.minimum)
        if None in charges:
            raise ValueError("missing_charges")
        lines = []
        for o, n in pairs:
            if (o.quote, o.freight, o.handling, o.minimum) != charges:
                raise ValueError("mixed_supplier_quotes")
            if (
                o.line in seen
                or type(n) is not int
                or not o.moq
                or o.available is None
                or not o.moq <= n <= o.available
            ):
                raise ValueError("invalid_packs")
            seen.add(o.line)
            lines.append(
                {
                    "line": o.line,
                    "product": o.product,
                    "packs": n,
                    "units": n * o.pack,
                    "unit": o.unit,
                    "price": o.price,
                    "gst_bps": o.gst,
                    "discount_bps": o.discount,
                    "inclusive": o.inclusive,
                    **amounts(o, n),
                }
            )
        goods = sum(r["goods"] for r in lines)
        if goods < first.minimum:
            raise ValueError("minimum_order_value")
        for field, charge in [("freight", first.freight), ("handling", first.handling)]:
            for row, share in zip(lines, allocate(charge, lines), strict=True):
                row[field] = share
        for row in lines:
            row["landed"] = row["goods"] + row["freight"] + row["handling"]
            row["paise_per_unit"] = format(Decimal(row["landed"]) / row["units"], ".8f")
        orders.append(
            {
                "supplier": supplier,
                "quote": first.quote,
                "minimum": first.minimum,
                "freight": first.freight,
                "handling": first.handling,
                "goods": goods,
                "landed": goods + first.freight + first.handling,
                "lines": lines,
            }
        )
    totals = {
        field: sum(r[field] for order in orders for r in order["lines"])
        for field in (
            "gross",
            "discount",
            "taxable",
            "gst",
            "goods",
            "freight",
            "handling",
            "landed",
        )
    }
    return {
        "policy": POLICY,
        "currency": "INR",
        "scale": "paise",
        "orders": orders,
        "totals": totals,
    }
