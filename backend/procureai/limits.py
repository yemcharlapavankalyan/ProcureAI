"""Shared PostgreSQL fixed windows. Reservations commit independently of business work."""

from contextlib import contextmanager
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from .models import RequestLease, UsageBucket

DAY = 86400


class Restricted(HTTPException):
    def __init__(self, kind, wait=None):
        self.kind = kind
        super().__init__(
            429 if wait else 503, headers={"Retry-After": str(wait)} if wait else None
        )


def now(db):
    return int(db.scalar(select(func.extract("epoch", func.clock_timestamp()))))


def count(db, stamp, scope, kind, amount, limit=None, period=60):
    start = stamp - stamp % period
    table = UsageBucket
    stmt = insert(table).values(
        scope=scope,
        kind=kind,
        bucket=start,
        amount=amount,
        cleanup=start + (31 * DAY if period == DAY else 120),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[table.scope, table.kind, table.bucket],
        set_={"amount": table.amount + amount},
    ).returning(table.amount)
    total = db.scalar(stmt)
    if limit is not None and total > limit:
        raise Restricted(kind, start + period - stamp)


class Meter:
    def __init__(self, request):
        self.sessions = request.app.state.control.sessions
        self.settings = request.app.state.settings
        self.limits = self.settings.limits
        host = request.client.host if request.client else "unknown"
        self.peer = "peer:" + sha256(host.encode()).hexdigest()
        self.scope = None

    def authentication(self, failed=False):
        with self.sessions.begin() as db:
            stamp = now(db)
            if not failed:
                count(
                    db,
                    stamp,
                    self.peer,
                    "authentication",
                    1,
                    self.limits.auth_per_minute,
                )
            count(
                db,
                stamp,
                self.peer,
                "failed_auth",
                int(failed),
                # Check exhaustion before looking up another token. A failed
                # attempt itself consumes the last slot and still returns 401.
                self.limits.failures_per_minute - int(not failed),
            )

    @contextmanager
    def admit(self, org):
        self.scope = f"org:{org}"
        lease = uuid4().hex
        with self.sessions.begin() as db:
            # A minute bucket alone cannot serialize admissions across a rollover.
            # Use a separate transaction-scoped namespace, away from business locks.
            db.execute(select(func.pg_advisory_xact_lock(0x50524149, org)))
            stamp = now(db)
            count(db, stamp, self.scope, "requests", 1, self.limits.requests_per_minute)
            db.execute(
                delete(RequestLease).where(
                    RequestLease.org_id == org, RequestLease.expires <= stamp
                )
            )
            active = db.scalar(
                select(func.count())
                .select_from(RequestLease)
                .where(RequestLease.org_id == org)
            )
            if active >= self.limits.concurrent:
                raise Restricted("concurrent", 1)
            db.add(RequestLease(id=lease, org_id=org, expires=stamp + 900))
            if uuid4().int % 100 == 0:
                db.execute(delete(UsageBucket).where(UsageBucket.cleanup <= stamp))
                db.execute(delete(RequestLease).where(RequestLease.expires <= stamp))
        try:
            yield
        finally:
            with self.sessions.begin() as db:
                db.execute(delete(RequestLease).where(RequestLease.id == lease))

    def resource(self, kind, amount=0):
        with self.sessions.begin() as db:
            stamp = now(db)
            count(
                db,
                stamp,
                self.scope,
                kind,
                1,
                getattr(self.limits, kind + "_per_minute"),
            )
            count(db, stamp, self.scope, kind + "_requests", 1, period=DAY)
            if kind == "upload":
                count(
                    db,
                    stamp,
                    self.scope,
                    "uploaded_bytes",
                    amount,
                    self.limits.upload_bytes_per_day,
                    DAY,
                )

    def reserve(self, provider, audio_ms=0, submit=False):
        s = self.settings
        if s.demo_mode or s.providers_disabled or provider in s.disabled_providers:
            raise Restricted(provider)
        with self.sessions.begin() as db:
            stamp = now(db)
            count(
                db,
                stamp,
                "all",
                "daily_provider",
                1,
                self.limits.global_provider_per_day,
                DAY,
            )
            count(
                db,
                stamp,
                self.scope,
                "provider_attempts",
                1,
                self.limits.provider_per_day,
                DAY,
            )
            count(db, stamp, self.scope, provider + "_attempts", 1, period=DAY)
            kind = {
                "saaras": "transcribe",
                "bulbul": "synthesize",
                "mayura": "translate",
                "document": "extract",
            }.get(provider)
            if kind:
                count(
                    db,
                    stamp,
                    self.scope,
                    kind,
                    1,
                    getattr(self.limits, kind + "_per_minute"),
                )
            if submit:
                count(
                    db,
                    stamp,
                    self.scope,
                    "documents",
                    1,
                    self.limits.documents_per_day,
                    DAY,
                )
            if audio_ms:
                count(
                    db,
                    stamp,
                    self.scope,
                    "audio_reserved_ms",
                    audio_ms,
                    self.limits.audio_seconds_per_day * 1000,
                    DAY,
                )
        return stamp

    def measured(self, stamp, usage=None, output_ms=None):
        usage = usage or {}
        total = usage.get("total_tokens")
        if total is None:
            total = sum(
                n
                for n in (
                    usage.get("prompt_tokens", usage.get("input_tokens")),
                    usage.get("completion_tokens", usage.get("output_tokens")),
                )
                if type(n) is int and n >= 0
            )
        with self.sessions.begin() as db:
            if type(total) is int and total > 0:
                count(db, stamp, self.scope, "reported_tokens", total, period=DAY)
            if output_ms is not None:
                count(
                    db,
                    stamp,
                    self.scope,
                    "audio_reserved_ms",
                    output_ms - 30000,
                    period=DAY,
                )
                count(db, stamp, self.scope, "synthesized_ms", output_ms, period=DAY)

    def report(self):
        with self.sessions.begin() as db:
            stamp = now(db)
            start = stamp - stamp % DAY
            rows = db.execute(
                select(UsageBucket.kind, UsageBucket.amount).where(
                    UsageBucket.scope == self.scope,
                    UsageBucket.bucket == start,
                    UsageBucket.cleanup > start + DAY,
                )
            )
            return {
                "window_start_utc": start,
                "reset_utc": start + DAY,
                "counters": dict(rows.all()),
                "limits": self.limits.model_dump(exclude={"global_provider_per_day"}),
            }
