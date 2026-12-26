import csv
import io
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BeforeValidator, Field, ValidationError, field_validator
from sqlalchemy import String, cast, func, or_, select

from .access import Input, Name, Read, Write
from .models import Movement, Product, Sale
from .observability import request_id

router = APIRouter(prefix="/api/v1", tags=["Inventory"])


def whole(value):
    if type(value) is int or (
        isinstance(value, str) and value.isascii() and value.isdecimal()
    ):
        return value
    raise ValueError("Expected whole units")


Count = Annotated[int, Field(ge=0, le=1000000000), BeforeValidator(whole)]
Positive = Annotated[int, Field(gt=0, le=1000000000), BeforeValidator(whole)]
Sku = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,49}$")]


class Stock(Input):
    on_hand: Count
    incoming: Count = 0
    reserved: Count = 0

    @field_validator("reserved")
    @classmethod
    def available(cls, value, info):
        if value > info.data.get("on_hand", 0):
            raise ValueError("Reservations exceed stock")
        return value


class Item(Stock):
    sku: Sku
    name: Name
    category: Name
    aliases: list[Name] = Field(default_factory=list, max_length=30)
    unit: Literal["piece", "g", "ml"]
    pack_size: Positive = 1
    reorder: Count = 0
    safety: Count = 0

    @field_validator("aliases", mode="before")
    @classmethod
    def split_aliases(cls, value):
        if isinstance(value, str):
            return value.split("|") if value else []
        return value


class Daily(Input):
    sku: Sku
    day: date
    quantity: Count

    @field_validator("day", mode="before")
    @classmethod
    def iso_date(cls, value):
        if isinstance(value, str) and len(value) == 10:
            return date.fromisoformat(value)
        raise ValueError("Expected ISO date")

    @field_validator("day")
    @classmethod
    def historical(cls, day):
        if day > date.today():
            raise ValueError("Future sale")
        return day


def active(ctx):
    return ctx.query(Product).where(Product.active)


def item(ctx, product_id, lock=False):
    row = ctx.get(Product, product_id, lock)
    if not row.active:
        raise HTTPException(404)
    return row


def save(ctx, data, row=None):
    values = data.model_dump()
    values["sku"] = data.sku.upper()
    before = (0, 0, 0)
    reason = "initial"
    if row is None:
        row = Product(org_id=ctx.org, **values)
        ctx.db.add(row)
    else:
        if values["sku"] != row.sku or row.unit != data.unit:
            raise HTTPException(409)
        reason = "snapshot"
        before = (row.on_hand, row.incoming, row.reserved)
        for key, value in values.items():
            setattr(row, key, value)
    ctx.db.flush()
    deltas = (
        row.on_hand - before[0],
        row.incoming - before[1],
        row.reserved - before[2],
    )
    if any(deltas) or reason == "initial":
        ctx.db.add(
            Movement(
                org_id=ctx.org,
                actor=ctx.user.id,
                product_id=row.id,
                delta=deltas[0],
                inbound_delta=deltas[1],
                reserved_delta=deltas[2],
                reason=reason,
            )
        )
    ctx.record("inventory." + reason, row.id)
    return row


@router.post("/inventory", status_code=201)
def create(data: Item, ctx: Write):
    return save(ctx, data)


@router.get("/inventory")
def inventory(
    ctx: Read,
    q: str = "",
    category: str | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    stmt = active(ctx)
    if q:
        stmt = stmt.where(
            or_(
                *(
                    field.icontains(q, autoescape=True)
                    for field in [
                        Product.sku,
                        Product.name,
                        cast(Product.aliases, String),
                    ]
                )
            )
        )
    if category:
        stmt = stmt.where(Product.category == category)
    return list(ctx.db.scalars(stmt.order_by(Product.id).offset(offset).limit(limit)))


@router.get("/inventory/{product_id}")
def detail(product_id: int, ctx: Read):
    return item(ctx, product_id)


@router.put("/inventory/{product_id}")
def replace(product_id: int, data: Item, ctx: Write):
    return save(ctx, data, item(ctx, product_id, True))


@router.delete("/inventory/{product_id}")
def archive(product_id: int, ctx: Write):
    row = item(ctx, product_id, True)
    if row.committed or row.on_hand or row.incoming or row.reserved:
        raise HTTPException(409)
    row.active = False
    ctx.record("inventory.archived", row.id)
    return {"archived": True}


@router.get("/inventory/{product_id}/movements")
def movements(product_id: int, ctx: Read):
    ctx.get(Product, product_id)
    return list(
        ctx.db.scalars(
            ctx.query(Movement)
            .where(Movement.product_id == product_id)
            .order_by(Movement.id.desc())
            .limit(100)
        )
    )


async def bounded(request: Request, media: str, maximum: int):
    if request.headers.get("content-type", "").split(";")[0].lower() != media:
        raise HTTPException(415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > maximum:
            raise HTTPException(413)
        body.extend(chunk)
    return bytes(body)


async def csv_body(request: Request):
    return await bounded(request, "text/csv", 1_000_000)


def parse_csv(raw, schema, existing):
    rows = []
    errors = []
    seen = set()
    try:
        reader = csv.DictReader(
            io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
        fields = reader.fieldnames or []
        if (
            len(set(fields)) != len(fields)
            or set(fields) - schema.model_fields.keys()
            or any(
                f.is_required() and name not in fields
                for name, f in schema.model_fields.items()
            )
        ):
            return [], [{"row": 1, "code": "INVALID_HEADER"}]
        for n, record in enumerate(reader, 2):
            if n > 1001:
                raise HTTPException(413)
            try:
                row = schema.model_validate(record)
            except ValidationError as exc:
                errors.append(
                    {
                        "row": n,
                        "code": "INVALID_VALUE",
                        "fields": [
                            e["loc"][0]
                            for e in exc.errors()
                            if e["loc"] and e["loc"][0] in schema.model_fields
                        ],
                    }
                )
                continue
            row.sku = row.sku.upper()
            key = (row.sku, row.day) if schema is Daily else row.sku
            if key in seen or key in existing:
                errors.append({"row": n, "code": "DUPLICATE"})
            seen.add(key)
            rows.append((n, row))
    except (csv.Error, UnicodeError):
        errors.append({"row": len(rows) + 2, "code": "INVALID_CSV"})
    if not rows and not errors:
        errors.append({"row": 1, "code": "EMPTY"})
    return rows, errors


@router.post(
    "/imports/{kind}",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"text/csv": {"schema": {"type": "string"}}},
        }
    },
)
def bulk(
    kind: Literal["inventory", "sales"],
    ctx: Write,
    request: Request,
    raw: Annotated[bytes, Depends(csv_body)],
):
    request.state.meter.resource("upload", len(raw))
    return import_rows(kind, ctx, raw)


def import_rows(kind, ctx, raw):
    products = {p.sku: p for p in ctx.db.scalars(ctx.query(Product))}
    sales = kind == "sales"
    rows, errors = parse_csv(
        raw, Daily if sales else Item, set() if sales else products
    )
    if sales:
        existing = set(
            ctx.db.execute(
                select(Sale.product_id, Sale.day).where(
                    Sale.org_id == ctx.org, Sale.day.in_([r.day for _, r in rows])
                )
            )
        )
        for n, r in rows:
            product = products.get(r.sku)
            if not product or not product.active:
                errors.append({"row": n, "code": "UNKNOWN_SKU"})
            elif (product.id, r.day) in existing:
                errors.append({"row": n, "code": "DUPLICATE"})
    if errors:
        return JSONResponse(
            {
                "error": {
                    "code": "INVALID_BATCH",
                    "message": "No records imported",
                    "request_id": request_id.get(),
                    "rows": errors,
                }
            },
            status_code=422,
        )
    for _, row in rows:
        if sales:
            ctx.db.add(
                Sale(
                    org_id=ctx.org,
                    product_id=products[row.sku].id,
                    day=row.day,
                    quantity=row.quantity,
                )
            )
        else:
            save(ctx, row)
    ctx.record(kind + ".imported", len(rows))
    return {"imported": len(rows)}


def shortage(product, days, total, window, horizon):
    available = product.on_hand - product.reserved
    committed = getattr(product, "committed", 0) or 0
    projected = available + product.incoming + committed
    demand = (total * horizon + window - 1) // window if days == window else None
    target = max(product.reorder, (demand or 0) + product.safety)
    gap = max(0, target - projected)
    priority = (
        "critical"
        if not available
        else "high"
        if gap
        else "watch"
        if projected <= product.reorder + product.safety
        else "normal"
    )
    return {
        "product_id": product.id,
        "sku": product.sku,
        "unit": product.unit,
        "available": available,
        "incoming": product.incoming,
        **({"committed": committed} if committed else {}),
        "projected": projected,
        "reorder": product.reorder,
        "safety": product.safety,
        "observed_days": days,
        "window": window,
        "horizon": horizon,
        "sold": total,
        "demand": demand,
        "source": "history" if demand is not None else "incomplete_history_floor",
        "target": target,
        "shortage": gap,
        "priority": priority,
    }


@router.get("/shortages")
def shortages(
    ctx: Read,
    window: Annotated[int, Query(ge=1, le=365)] = 7,
    horizon: Annotated[int, Query(ge=1, le=90)] = 7,
):
    return shortage_rows(ctx, window, horizon)


def shortage_rows(ctx, window, horizon, ids=None):
    from sqlalchemy.orm import undefer

    today = date.today()
    sales_filter = Sale.product_id.in_(ids) if ids is not None else True
    products = active(ctx).options(undefer(Product.committed))
    if ids is not None:
        products = products.where(Product.id.in_(ids))
    totals = {
        pk: (days, total)
        for pk, days, total in ctx.db.execute(
            select(Sale.product_id, func.count(), func.sum(Sale.quantity))
            .where(
                Sale.org_id == ctx.org,
                Sale.day.between(today - timedelta(days=window - 1), today),
                sales_filter,
            )
            .group_by(Sale.product_id)
        )
    }
    return [
        shortage(p, *totals.get(p.id, (0, 0)), window, horizon)
        for p in ctx.db.scalars(products.order_by(Product.id))
    ]


@router.get("/inventory/{product_id}/sales")
def sales_history(
    product_id: int, ctx: Read, limit: Annotated[int, Query(ge=1, le=365)] = 30
):
    ctx.get(Product, product_id)
    return list(
        ctx.db.scalars(
            ctx.query(Sale)
            .where(Sale.product_id == product_id)
            .order_by(Sale.day.desc())
            .limit(limit)
        )
    )
