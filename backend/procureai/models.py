"""Database constraints protect organization boundaries even on direct writes."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func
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
