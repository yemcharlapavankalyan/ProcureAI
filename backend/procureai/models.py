"""Database constraints protect organization boundaries even on direct writes."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    demo_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Owned:
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)


class User(Owned, Base):
    __tablename__ = "users"
    name: Mapped[str]
    role: Mapped[str]
    digest: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now() + interval '7 days'")
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        UniqueConstraint("org_id", "name"),
        UniqueConstraint("org_id", "id"),
        CheckConstraint("role IN ('owner','editor','viewer')"),
    )


class Audit(Owned, Base):
    __tablename__ = "audit"
    actor: Mapped[int]
    correlation: Mapped[str | None]
    changes: Mapped[dict | None] = mapped_column(JSON)
    action: Mapped[str]
    target: Mapped[int]
    created: Mapped[datetime] = mapped_column(server_default=func.now())


def link(field, table):
    return ForeignKeyConstraint(["org_id", field], [table + ".org_id", table + ".id"])


class Product(Owned, Base):
    __tablename__ = "products"
    sku: Mapped[str]
    name: Mapped[str]
    category: Mapped[str]
    aliases: Mapped[list[str]] = mapped_column(JSON)
    unit: Mapped[str]
    pack_size: Mapped[int]
    reorder: Mapped[int]
    safety: Mapped[int]
    on_hand: Mapped[int]
    committed: Mapped[int] = mapped_column(
        BigInteger, server_default="0", deferred=True
    )
    incoming: Mapped[int]
    reserved: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "sku"),
        CheckConstraint("committed>=0", name="positive_commitment"),
        CheckConstraint(
            "on_hand >= reserved AND reserved>=0 AND incoming>=0 AND pack_size>0 AND reorder>=0 AND safety>=0"
        ),
        CheckConstraint("unit in ('g','ml','piece')"),
    )


class Movement(Owned, Base):
    __tablename__ = "movements"
    product_id: Mapped[int]
    actor: Mapped[int]
    delta: Mapped[int]
    inbound_delta: Mapped[int]
    reserved_delta: Mapped[int]
    reason: Mapped[str]
    created: Mapped[datetime] = mapped_column(server_default=func.now())
    __table_args__ = (link("product_id", "products"), link("actor", "users"))


class Sale(Owned, Base):
    __tablename__ = "sales"
    product_id: Mapped[int]
    day: Mapped[date]
    quantity: Mapped[int]
    __table_args__ = (
        link("product_id", "products"),
        UniqueConstraint("org_id", "product_id", "day"),
        CheckConstraint("quantity>=0"),
    )


class Supplier(Owned, Base):
    __tablename__ = "suppliers"
    name: Mapped[str]
    city: Mapped[str]
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "name"),
    )


class Listing(Owned, Base):
    __tablename__ = "supplier_products"
    supplier_id: Mapped[int]
    product_id: Mapped[int]
    code: Mapped[str]
    __table_args__ = (
        link("supplier_id", "suppliers"),
        link("product_id", "products"),
        UniqueConstraint("org_id", "supplier_id", "code"),
        UniqueConstraint("org_id", "supplier_id", "product_id"),
    )


class Quote(Owned, Base):
    __tablename__ = "quotes"
    supplier_id: Mapped[int]
    reference: Mapped[str]
    issued: Mapped[date]
    valid_until: Mapped[date]
    freight: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    terms: Mapped[str | None]
    gst_inclusive: Mapped[bool | None]
    handling: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    minimum_order: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    __table_args__ = (
        link("supplier_id", "suppliers"),
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "supplier_id", "reference"),
        CheckConstraint("valid_until>=issued AND freight>=0"),
        CheckConstraint(
            "handling>=0 AND minimum_order>=0", name="quote_fees_nonnegative"
        ),
    )


class Line(Owned, Base):
    __tablename__ = "quote_items"
    quote_id: Mapped[int]
    product_id: Mapped[int | None]
    description: Mapped[str]
    sku: Mapped[str | None]
    unit: Mapped[str]
    size: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    allocated: Mapped[int] = mapped_column(server_default="0")
    available: Mapped[int | None]
    moq: Mapped[int | None]
    lead_days: Mapped[int | None]
    gst: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    discount: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    evidence: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        link("quote_id", "quotes"),
        link("product_id", "products"),
        CheckConstraint(
            "allocated >= 0 AND (allocated=0 OR (available IS NOT NULL AND allocated<=available))",
            name="allocation_limit",
        ),
        CheckConstraint(
            "price>0 AND size>0 AND available>=0 AND moq>0 AND lead_days>=0 AND gst BETWEEN 0 AND 100 AND discount BETWEEN 0 AND 100"
        ),
        UniqueConstraint("org_id", "quote_id", "description", "size", "unit"),
    )


class Document(Owned, Base):
    __tablename__ = "documents"
    checksum: Mapped[str]
    content: Mapped[bytes] = mapped_column(deferred=True)
    status: Mapped[str] = mapped_column(default="uploaded")
    job: Mapped[str | None]
    extraction: Mapped[dict | None] = mapped_column(JSON)
    failure: Mapped[str | None]
    quote_id: Mapped[int | None]
    __table_args__ = (
        link("quote_id", "quotes"),
        UniqueConstraint("org_id", "checksum"),
        CheckConstraint("octet_length(content) BETWEEN 1 AND 5000000"),
    )


class ProposalRecord(Owned):
    actor: Mapped[int]
    key: Mapped[str]
    created: Mapped[datetime] = mapped_column(server_default=func.now())


class ProcurementRequest(ProposalRecord, Base):
    __tablename__ = "procurement_requests"
    parameters: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        link("actor", "users"),
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "actor", "key"),
    )


class Plan(ProposalRecord, Base):
    __tablename__ = "plans"
    request_id: Mapped[int]
    version: Mapped[int]
    snapshot: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        link("actor", "users"),
        link("request_id", "procurement_requests"),
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "request_id", "version"),
        UniqueConstraint("org_id", "request_id", "actor", "key"),
    )


class PlanItem(Owned, Base):
    __tablename__ = "plan_items"
    plan_id: Mapped[int]
    line_id: Mapped[int]
    product_id: Mapped[int]
    supplier_id: Mapped[int]
    packs: Mapped[int]
    __table_args__ = (
        link("plan_id", "plans"),
        link("line_id", "quote_items"),
        link("product_id", "products"),
        link("supplier_id", "suppliers"),
        UniqueConstraint("org_id", "plan_id", "line_id"),
        CheckConstraint("packs>0"),
    )


class Scenario(ProposalRecord, Base):
    __tablename__ = "scenarios"
    plan_id: Mapped[int]
    overrides: Mapped[dict] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    comparison: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        link("actor", "users"),
        link("plan_id", "plans"),
        UniqueConstraint("org_id", "plan_id", "actor", "key"),
    )


class Conversation(ProposalRecord, Base):
    __tablename__ = "conversations"
    language: Mapped[str]
    pending: Mapped[dict | None] = mapped_column(JSON)
    active_run: Mapped[int | None]
    __table_args__ = (
        link("actor", "users"),
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "actor", "key"),
    )


class AgentRun(ProposalRecord, Base):
    __tablename__ = "agent_runs"
    conversation_id: Mapped[int]
    fingerprint: Mapped[str]
    status: Mapped[str]
    checkpoint: Mapped[dict] = mapped_column(JSON)
    response: Mapped[dict | None] = mapped_column(JSON)
    metrics: Mapped[list] = mapped_column(JSON, default=list)
    retries: Mapped[int] = mapped_column(default=0)
    updated: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
    error: Mapped[str | None]
    audio: Mapped[bytes | None] = mapped_column(deferred=True)
    speech_key: Mapped[str | None]
    __table_args__ = (
        link("actor", "users"),
        link("conversation_id", "conversations"),
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "conversation_id", "key"),
    )


class ConversationMessage(Owned, Base):
    __tablename__ = "conversation_messages"
    run_id: Mapped[int]
    conversation_id: Mapped[int]
    role: Mapped[str]
    body: Mapped[str]
    created: Mapped[datetime] = mapped_column(server_default=func.now())
    __table_args__ = (
        link("run_id", "agent_runs"),
        link("conversation_id", "conversations"),
        UniqueConstraint("org_id", "run_id", "role"),
    )


class ToolCall(Owned, Base):
    __tablename__ = "agent_tools"
    run_id: Mapped[int]
    tool: Mapped[str]
    status: Mapped[str]
    elapsed_ms: Mapped[int]
    __table_args__ = (link("run_id", "agent_runs"),)


class Review(Owned, Base):
    __tablename__ = "reviews"
    plan_id: Mapped[int]
    request_id: Mapped[int]
    version: Mapped[int]
    fingerprint: Mapped[str]
    policy: Mapped[str]
    total: Mapped[int] = mapped_column(BigInteger)
    selection: Mapped[list] = mapped_column(JSON)
    actor: Mapped[int]
    created: Mapped[datetime] = mapped_column(server_default=func.now())
    expires: Mapped[date]
    status: Mapped[str]
    __table_args__ = (
        link("actor", "users"),
        link("plan_id", "plans"),
        link("request_id", "procurement_requests"),
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "plan_id"),
        CheckConstraint(
            "status in ('pending','approved','rejected','stale','expired','executed') AND total>=0 AND version>0"
        ),
    )


class Decision(Owned, Base):
    __tablename__ = "decisions"
    review_id: Mapped[int]
    actor: Mapped[int]
    fingerprint: Mapped[str]
    outcome: Mapped[str]
    note: Mapped[str | None]
    created: Mapped[datetime] = mapped_column(server_default=func.now())
    __table_args__ = (
        link("actor", "users"),
        link("review_id", "reviews"),
        UniqueConstraint("org_id", "review_id"),
        CheckConstraint(
            "outcome='approved' OR (outcome='rejected' AND note IS NOT NULL)"
        ),
    )


class PurchaseOrder(Owned, Base):
    __tablename__ = "purchase_orders"
    review_id: Mapped[int]
    supplier_id: Mapped[int]
    quote_id: Mapped[int]
    number: Mapped[str] = mapped_column(unique=True)
    actor: Mapped[int]
    created: Mapped[datetime] = mapped_column(server_default=func.now())
    expected: Mapped[date]
    status: Mapped[str]
    bill: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        link("review_id", "reviews"),
        link("supplier_id", "suppliers"),
        link("quote_id", "quotes"),
        link("actor", "users"),
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "review_id", "supplier_id"),
        CheckConstraint("status in ('issued','partial','received','cancelled')"),
    )


class OrderLine(Owned, Base):
    __tablename__ = "order_lines"
    order_id: Mapped[int]
    line_id: Mapped[int]
    product_id: Mapped[int]
    units: Mapped[int] = mapped_column(BigInteger)
    received: Mapped[int] = mapped_column(BigInteger, server_default="0")
    __table_args__ = (
        link("order_id", "purchase_orders"),
        link("line_id", "quote_items"),
        link("product_id", "products"),
        UniqueConstraint("org_id", "order_id", "line_id"),
        CheckConstraint("units>0 AND received>=0 AND received<=units"),
    )


class Command(ProposalRecord, Base):
    __tablename__ = "procurement_commands"
    fingerprint: Mapped[str]
    response: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        link("actor", "users"),
        UniqueConstraint("org_id", "actor", "key"),
    )


class UsageBucket(Base):
    __tablename__ = "usage_buckets"
    scope: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    bucket: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    cleanup: Mapped[int] = mapped_column(BigInteger, index=True)


class RequestLease(Base):
    __tablename__ = "request_leases"
    id: Mapped[str] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(index=True)
    expires: Mapped[int] = mapped_column(BigInteger, index=True)
