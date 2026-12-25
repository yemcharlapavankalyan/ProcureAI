"""Database constraints protect organization boundaries even on direct writes."""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)


class Owned:
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)


class User(Owned, Base):
    __tablename__ = "users"
    name: Mapped[str]
    role: Mapped[str]
    digest: Mapped[str] = mapped_column(unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        UniqueConstraint("org_id", "name"),
        UniqueConstraint("org_id", "id"),
        CheckConstraint("role IN ('owner','editor','viewer')"),
    )


class Audit(Owned, Base):
    __tablename__ = "audit"
    actor: Mapped[int]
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
    incoming: Mapped[int]
    reserved: Mapped[int]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        UniqueConstraint("org_id", "sku"),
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
