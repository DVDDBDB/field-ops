"""Shared request context: authentication + tenant scoping.

Every protected route depends on `get_ctx`, which yields the signed-in user and
their company. All reads/writes must go through `scoped()` / `get_scoped()` so
data never leaks across companies (cross-company ids resolve to 404).
"""
from dataclasses import dataclass
from datetime import timezone
from typing import Optional

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, Request

from core.db import db
from core.models import Company, User, utcnow
from core.security import decode_token


@dataclass
class Ctx:
    user: User
    company: Company
    sid: str

    @property
    def user_id(self) -> str:
        return self.user.id

    @property
    def company_id(self) -> str:
        return self.company.id

    @property
    def role(self) -> str:
        return self.user.role

    def actor(self) -> dict:
        return {"id": self.user.id, "name": self.user.name, "role": self.user.role}


def to_oid(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=404, detail="Not found")


def scoped(ctx: Ctx, extra: Optional[dict] = None) -> dict:
    """Mongo filter limited to the caller's company."""
    return {"company_id": ctx.company_id, **(extra or {})}


async def get_scoped(ctx: Ctx, collection: str, record_id: str, detail: str = "Not found") -> dict:
    doc = await db[collection].find_one(scoped(ctx, {"_id": to_oid(record_id)}))
    if not doc:
        raise HTTPException(status_code=404, detail=detail)
    return doc


def _unauthorized(detail: str = "Session ended. Please sign in again.") -> HTTPException:
    return HTTPException(status_code=401, detail=detail)


async def get_ctx_any(request: Request) -> Ctx:
    """Authenticated context; allows users who still must change their password."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise _unauthorized("Not authenticated")
    return await ctx_from_token(header[7:])


async def ctx_from_token(token: str) -> Ctx:
    """Shared by REST (Bearer header) and WebSocket (?token=) authentication."""
    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Session expired. Please sign in again.")
    except jwt.InvalidTokenError:
        raise _unauthorized("Invalid session")
    session = await db.sessions.find_one({"sid": payload.get("sid")})
    if not session or session.get("user_id") != payload.get("sub"):
        raise _unauthorized()
    expires_at = session["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < utcnow():
        raise _unauthorized("Session expired. Please sign in again.")
    user = User.from_mongo(await db.users.find_one({"_id": to_oid(payload["sub"])}))
    if not user or user.status != "active":
        await db.sessions.delete_many({"user_id": payload["sub"]})
        raise _unauthorized()
    company = Company.from_mongo(await db.companies.find_one({"_id": to_oid(user.company_id)}))
    if not company:
        raise _unauthorized()
    return Ctx(user=user, company=company, sid=session["sid"])


async def get_ctx(ctx: Ctx = Depends(get_ctx_any)) -> Ctx:
    if ctx.user.must_change_password:
        raise HTTPException(status_code=403, detail="Set a new password to continue")
    return ctx


def require_roles(*roles: str):
    async def _dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if ctx.role not in roles:
            raise HTTPException(status_code=403, detail="You don't have permission to do this")
        return ctx

    return _dep
