"""Local operator provisioning and organization-scoped request transactions."""

import argparse
import hashlib
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import load_settings
from .database import Database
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


def provision(session, org, name, role):
    token = secrets.token_urlsafe(32)
    user = User(org_id=org, name=name, role=role, digest=digest(token))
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
    if (
        not credentials
        or len(request.headers.getlist("authorization")) != 1
        or len(credentials.credentials) > 256
    ):
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
    db = request.app.state.db
    if not db:
        raise HTTPException(503)
    with db.sessions.begin() as session:
        user = session.scalar(
            select(User).where(
                User.digest == digest(credentials.credentials), User.active
            )
        )
        if not user:
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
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
        not ctx.user.active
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("organization")
    parser.add_argument("username")
    args = parser.parse_args()
    with Database(load_settings()).sessions.begin() as session:
        _, token = bootstrap(session, args.organization, args.username)
        destination = save_token(token)
    print("Private owner credential saved to", destination)
