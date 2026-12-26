from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BeforeValidator, Field, model_validator

from .access import Input, Name, Read, Write
from .inventory import Count, Positive, Sku, active, item, shortages
from .matching import convert, match
from .models import Line, Listing, Quote, Supplier

router = APIRouter(prefix="/api/v1", tags=["Supply"])


def exact(value):
    if isinstance(value, (float, bool)):
        raise ValueError("Send decimal strings for fractional amounts")  # noqa: TRY004 - Pydantic converts ValueError to a field error
    return value


Money = Annotated[
    Decimal, Field(ge=0, max_digits=14, decimal_places=2), BeforeValidator(exact)
]
Rate = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2), BeforeValidator(exact)]


class Profile(Input):
    name: Name
    city: Name


class CatalogEntry(Input):
    product_id: Positive
    code: Sku


class Offer(Input):
    sku: Sku | None = None
    description: Name
    unit: Literal["kg", "g", "ml", "l", "piece"]
    size: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    price: Money = Field(gt=0)
    available: Count | None = None
    moq: Positive | None = None
    lead_days: Count | None = None
    gst: Rate | None = None
    discount: Rate | None = None

    @model_validator(mode="after")
    def packs(self):
        convert(self.size, self.unit)
        return self


class Quotation(Input):
    supplier_id: Positive
    reference: Name
    issued: date
    valid_until: date
    freight: Money | None = None
    terms: Name | None = None
    gst_inclusive: bool | None = Field(None, strict=True)
    handling: Money | None = None
    minimum_order: Money | None = None
    lines: list[Offer] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def dates(self):
        if self.valid_until < self.issued:
            raise ValueError("Invalid date range")
        return self


@router.post("/suppliers", status_code=201)
def supplier(data: Profile, ctx: Write):
    row = Supplier(org_id=ctx.org, **data.model_dump())
    ctx.db.add(row)
    ctx.db.flush()
    ctx.record("supplier.created", row.id)
    return row


@router.get("/suppliers")
def suppliers(ctx: Read):
    return list(ctx.db.scalars(ctx.query(Supplier).order_by(Supplier.id)))


@router.post("/suppliers/{supplier_id}/catalog", status_code=201)
def catalog_entry(supplier_id: int, data: CatalogEntry, ctx: Write):
    ctx.get(Supplier, supplier_id)
    item(ctx, data.product_id)
    entry = Listing(
        org_id=ctx.org,
        supplier_id=supplier_id,
        product_id=data.product_id,
        code=data.code.upper(),
    )
    ctx.db.add(entry)
    ctx.db.flush()
    ctx.record("catalog.created", entry.id)
    return entry


@router.get("/suppliers/{supplier_id}/catalog")
def catalog(supplier_id: int, ctx: Read):
    ctx.get(Supplier, supplier_id)
    return list(
        ctx.db.scalars(ctx.query(Listing).where(Listing.supplier_id == supplier_id))
    )


def line_view(line):
    base, count = convert(line.size, line.unit)
    data = Offer.model_validate(line, from_attributes=True).model_dump(mode="json")
    return {
        **data,
        "remaining_packs": line.available - line.allocated
        if line.available is not None
        else None,
        "id": line.id,
        "product_id": line.product_id,
        "base_unit": base,
        "pack_units": count,
        "match": line.evidence,
    }


@router.get("/quotes/{quote_id}")
def quote_view(quote_id: int, ctx: Read):
    q = ctx.get(Quote, quote_id)
    return {
        "id": q.id,
        "supplier_id": q.supplier_id,
        "reference": q.reference,
        "issued": q.issued,
        "valid_until": q.valid_until,
        "freight": str(q.freight) if q.freight is not None else None,
        "terms": q.terms,
        "gst_inclusive": q.gst_inclusive,
        "handling": str(q.handling) if q.handling is not None else None,
        "minimum_order": str(q.minimum_order) if q.minimum_order is not None else None,
        "lines": [
            line_view(row)
            for row in ctx.db.scalars(
                ctx.query(Line).where(Line.quote_id == q.id).order_by(Line.id)
            )
        ],
    }


@router.post("/quotes", status_code=201)
def create_quote(data: Quotation, ctx: Write):
    entries = {e.code: e.product_id for e in catalog(data.supplier_id, ctx)}
    products = list(ctx.db.scalars(active(ctx)))
    q = Quote(org_id=ctx.org, **data.model_dump(exclude={"lines"}))
    ctx.db.add(q)
    ctx.db.flush()
    for line in data.lines:
        pk, evidence = match(line, products, entries)
        ctx.db.add(
            Line(
                org_id=ctx.org,
                quote_id=q.id,
                product_id=pk,
                evidence=evidence,
                **line.model_dump(),
            )
        )
    ctx.record("quote.created", q.id)
    return quote_view(q.id, ctx)


class Confirmation(Input):
    product_id: Positive


@router.post("/quote-items/{line_id}/confirm")
def confirm(line_id: int, data: Confirmation, ctx: Write):
    line = ctx.get(Line, line_id, True)
    product = item(ctx, data.product_id)
    if line.product_id or product.unit != convert(line.size, line.unit)[0]:
        raise HTTPException(409)
    line.product_id = product.id
    line.evidence = {
        **line.evidence,
        "confidence": "confirmed",
        "reviewer": ctx.user.id,
    }
    ctx.record("match.confirmed", line.id)
    return line_view(line)


def issues(q, line):
    flags = []
    if q.valid_until < date.today():
        flags.append("expired")
    if q.issued > date.today():
        flags.append("future")
    if any(
        v is None
        for v in [
            q.freight,
            q.terms,
            line.gst,
            line.discount,
            line.available,
            line.moq,
            line.lead_days,
        ]
    ):
        flags.append("incomplete_terms")
    if line.available is not None and line.available - line.allocated < (line.moq or 1):
        flags.append("below_moq")
    if line.product_id is None:
        flags.append("ambiguous_match")
    return flags


def offers(ctx, product_id=None):
    stmt = (
        ctx.query(Line)
        .join(Quote, Line.quote_id == Quote.id)
        .join(Supplier, Quote.supplier_id == Supplier.id)
        .where(Quote.org_id == ctx.org, Supplier.org_id == ctx.org)
        .add_columns(Quote, Supplier)
    )
    if product_id:
        stmt = stmt.where(Line.product_id == product_id)
    return ctx.db.execute(stmt.order_by(Line.id))


@router.get("/inventory/{product_id}/comparison")
def compare(product_id: int, ctx: Read):
    item(ctx, product_id)
    rows = []
    for line, q, s in offers(ctx, product_id):
        flags = issues(q, line)
        data = line_view(line)
        rows.append(
            {
                **data,
                "quote_id": q.id,
                "supplier": s.name,
                "valid_until": q.valid_until,
                "terms": q.terms,
                "gst_inclusive": q.gst_inclusive,
                "handling": str(q.handling) if q.handling is not None else None,
                "minimum_order": str(q.minimum_order)
                if q.minimum_order is not None
                else None,
                "freight": str(q.freight) if q.freight is not None else None,
                "issues": flags,
                "eligible": not flags,
                "base_price_per_unit": str(
                    (line.price / data["pack_units"]).quantize(Decimal("0.00000001"))
                ),
            }
        )
    return sorted(
        rows,
        key=lambda row: (
            not row["eligible"],
            Fraction(row["price"]) / row["pack_units"],
        ),
    )


ACTIONS = {
    "expired": "Request a fresh quotation",
    "future": "Wait for validity",
    "incomplete_terms": "Confirm missing charges or supply conditions",
    "below_moq": "Confirm available packs",
    "ambiguous_match": "Review product and pack evidence",
    "out_of_stock": "Check inbound arrival and replenish",
    "low_stock": "Review the uncovered requirement",
    "approaching_reorder": "Check planned deliveries",
    "missing_quote": "Request a current eligible offer",
}


@router.get("/recommendations")
def recommendations(ctx: Read):
    result = []
    covered = set()
    for line, q, _ in offers(ctx):
        flags = issues(q, line)
        if not flags:
            covered.add(line.product_id)
        for code in flags:
            result.append(
                {
                    "code": code,
                    "action": ACTIONS[code],
                    "quote_id": q.id,
                    "line_id": line.id,
                    "product_id": line.product_id,
                    "valid_until": q.valid_until,
                    "evidence": line.evidence,
                }
            )
    for record in shortages(ctx):
        code = {
            "critical": "out_of_stock",
            "high": "low_stock",
            "watch": "approaching_reorder",
        }.get(record["priority"])
        for issue in [
            code,
            "missing_quote" if record["product_id"] not in covered else None,
        ]:
            if issue:
                result.append(
                    {"code": issue, "action": ACTIONS[issue], "evidence": record}
                )
    return result
