"""Local operator provisioning and organization-scoped request transactions."""

import argparse
import hashlib
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import load_settings
from .database import Database
from .limits import Meter
from .models import Audit, Organization, User

router = APIRouter(prefix="/api/v1", tags=["Access"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Name = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")]


def save_token(token):
    directory = Path(__file__).resolve().parents[2] / "secrets"
    directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / f"owner-{secrets.token_hex(6)}.token"
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as file:
        file.write(token)
    return path


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def utc():
    return datetime.now(UTC)


def expiration(session):
    return utc() + timedelta(hours=session.info["settings"].credential_hours)


def valid(user, settings, expected=None):
    return (
        user.active
        and user.expires_at > utc()
        and user.last_seen > utc() - timedelta(minutes=settings.idle_minutes)
        and (expected is None or expected == user.digest)
    )


def provision(session, org, name, role):
    token = secrets.token_urlsafe(32)
    user = User(
        org_id=org,
        name=name,
        role=role,
        digest=digest(token),
        expires_at=expiration(session),
    )
    session.add(user)
    session.flush()
    return user, token


def bootstrap(session, organization, name):
    org = Organization(name=organization)
    session.add(org)
    session.flush()
    return provision(session, org.id, name, "owner")


@dataclass
class Context:
    db: Session
    user: User

    @property
    def org(self):
        return self.user.org_id

    def query(self, model):
        return select(model).where(model.org_id == self.org)

    def get(self, model, pk, lock=False):
        q = self.query(model).where(model.id == pk)
        row = self.db.scalar(q.with_for_update() if lock else q)
        if row is None:
            raise HTTPException(404)
        return row

    def record(self, action, target):
        self.db.add(
            Audit(org_id=self.org, actor=self.user.id, action=action, target=target)
        )


def authenticated(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
):
    db = request.app.state.db
    if not db:
        if not credentials or len(request.headers.getlist("authorization")) != 1:
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
        raise HTTPException(503)
    meter = Meter(request)
    meter.authentication()
    settings = meter.settings
    if (
        not credentials
        or len(request.headers.getlist("authorization")) != 1
        or len(credentials.credentials) > 256
    ):
        meter.authentication(failed=True)
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
    expected = digest(credentials.credentials)
    # Finish authentication before acquiring any business locks. Touch the
    # idle deadline in a short transaction, never during a provider call.
    with db.sessions.begin() as session:
        match = session.execute(
            select(User, Organization.demo_until)
            .join(Organization, User.org_id == Organization.id)
            .where(User.digest == expected)
        ).one_or_none()
        if (
            not match
            or not valid(match[0], settings)
            or settings.demo_mode != (match[1] is not None)
            or (match[1] is not None and match[1] <= utc())
        ):
            meter.authentication(failed=True)
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
        user, _until = match
        if (utc() - user.last_seen).total_seconds() > min(
            60, settings.idle_minutes * 15
        ):
            user.last_seen = utc()
        org, actor = user.org_id, user.id
    request.state.meter = meter
    request.state.credential = expected
    with meter.admit(org), db.sessions.begin() as session:
        user = session.get(User, actor)
        if not user or user.org_id != org or not valid(user, settings, expected):
            raise HTTPException(401)
        session.info["credential"] = expected
        if settings.demo_mode and request.method != "GET":
            route = request.scope["route"].path
            allowed = {
                "/api/v1/agent/conversations",
                "/api/v1/agent/conversations/{pk}/messages",
                "/api/v1/agent/conversations/{pk}/clarifications",
                "/api/v1/procurement-requests",
                "/api/v1/procurement-requests/{pk}/plans",
                "/api/v1/plans/{pk}/simulations",
                "/api/v1/plans/{pk}/submit",
                "/api/v1/approvals/{pk}/approve",
                "/api/v1/approvals/{pk}/reject",
                "/api/v1/approvals/{pk}/execute",
                "/api/v1/purchase-orders/{pk}/cancel",
                "/api/v1/purchase-orders/{pk}/receipts",
                "/api/v1/session/revoke",
            }
            if route not in allowed:
                raise HTTPException(403)
        yield Context(session, user)


Read = Annotated[Context, Depends(authenticated, scope="function")]


def writer(ctx: Read):
    if ctx.user.role == "viewer":
        raise HTTPException(403)
    # Serialize organization writes while taking and publishing planning snapshots.
    ctx.db.scalar(
        select(Organization.id).where(Organization.id == ctx.org).with_for_update()
    )
    # Revocation can commit while this transaction is waiting for the organization lock.
    org = ctx.org
    ctx.db.refresh(ctx.user, with_for_update=True)
    if (
        not valid(ctx.user, ctx.db.info["settings"], ctx.db.info.get("credential"))
        or ctx.org != org
        or ctx.user.role not in {"owner", "editor"}
    ):
        raise HTTPException(403)
    return ctx


Write = Annotated[Context, Depends(writer, scope="function")]


def owner(ctx: Write):
    if ctx.user.role != "owner":
        raise HTTPException(403)
    return ctx


Owner = Annotated[Context, Depends(owner, scope="function")]


class Member(Input):
    name: Name
    role: Literal["editor", "viewer"]


@router.get("/me")
def profile(ctx: Read):
    return {
        "organization": ctx.org,
        "id": ctx.user.id,
        "name": ctx.user.name,
        "role": ctx.user.role,
    }


@router.post("/members", status_code=201)
def invite(data: Member, ctx: Owner):
    user, token = provision(ctx.db, ctx.org, data.name, data.role)
    ctx.record("member.created", user.id)
    return {"id": user.id, "token": token}


@router.delete("/members/{member_id}")
def revoke(member_id: int, ctx: Owner):
    member = ctx.get(User, member_id, True)
    if member.role == "owner":
        raise HTTPException(409)
    member.active = False
    ctx.record("member.revoked", member.id)
    return {"revoked": True}


@router.get("/audit")
def history(ctx: Owner):
    return list(ctx.db.scalars(ctx.query(Audit).order_by(Audit.id.desc()).limit(100)))


@router.get("/session")
def session_info(ctx: Read):
    return {
        "expires_at": ctx.user.expires_at,
        "idle_minutes": ctx.db.info["settings"].idle_minutes,
        "demo": ctx.db.info["settings"].demo_mode,
    }


def replace_token(ctx):
    token = secrets.token_urlsafe(32)
    ctx.user.digest = digest(token)
    ctx.user.expires_at = expiration(ctx.db)
    ctx.user.last_seen = utc()
    ctx.user.active = True
    return token


def locked_actor(ctx):
    user = ctx.get(User, ctx.user.id, True)
    ctx.db.refresh(user, with_for_update=True)
    if not valid(user, ctx.db.info["settings"], ctx.db.info["credential"]):
        raise HTTPException(401)


@router.post("/session/rotate")
def rotate(ctx: Read):
    locked_actor(ctx)
    token = replace_token(ctx)
    ctx.record("session.rotated", ctx.user.id)
    return {"token": token, "expires_at": ctx.user.expires_at}


@router.post("/session/revoke")
def logout(ctx: Read):
    locked_actor(ctx)
    ctx.user.active = False
    ctx.record("session.revoked", ctx.user.id)
    return {"revoked": True}


@router.get("/usage")
def usage(ctx: Owner, request: Request):
    return request.state.meter.report()


def recover_owner(session, organization, username):
    user = session.scalar(
        select(User)
        .join(Organization)
        .where(
            Organization.name == organization,
            Organization.demo_until.is_(None),
            User.name == username,
            User.role == "owner",
        )
        .with_for_update()
    )
    if not user:
        raise SystemExit("Owner not found")
    ctx = Context(session, user)
    token = replace_token(ctx)
    ctx.record("owner.recovered", user.id)
    return token


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("organization")
    parser.add_argument("username")
    parser.add_argument("--recover-owner", action="store_true")
    args = parser.parse_args()
    with Database(load_settings()).sessions.begin() as session:
        if session.info["settings"].demo_mode:
            raise SystemExit("Use the isolated demo launcher")
        if args.recover_owner:
            token = recover_owner(session, args.organization, args.username)
        else:
            _, token = bootstrap(session, args.organization, args.username)
        destination = save_token(token)
    print("Private owner credential saved to", destination)
