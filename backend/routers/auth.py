import os
from datetime import timedelta
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from pymongo import ReturnDocument

from core.db import db
from core.deps import Ctx, get_ctx_any, to_oid
from services import tracking, webscope
from core.models import ADMIN, FE, RM, SA, SUP, Company, Session, User, utcnow
from core.security import (
    LOCKOUT_MINUTES,
    MAX_FAILED_LOGINS,
    MIN_PASSWORD_LENGTH,
    create_token,
    hash_password,
    new_session_id,
    session_expiry,
    verify_password,
)
from services import audit
from services import permissions as perms
from services.people import bad, email_taken, normalize_email, serialize_user

router = APIRouter(prefix="/auth", tags=["auth"])

INCORRECT = "Incorrect email or password"
LOCKED = "Too many attempts. Try again in 15 minutes."
DEACTIVATED = "Your account is deactivated. Contact your admin."
NO_GOOGLE_ACCOUNT = "No account found for this Google email. Ask your admin to invite you."
SHORT_PASSWORD = f"Password must be at least {MIN_PASSWORD_LENGTH} characters"

DEMO_SEED_KEY = "acme-demo"
DEMO_ACCOUNTS = {
    SA: "superadmin@acme-demo.in",
    ADMIN: "admin@acme-demo.in",
    RM: "rm.westsouth@acme-demo.in",
    SUP: "sneha.patil@acme-demo.in",
    FE: "amit.kumar@acme-demo.in",
}


class LoginIn(BaseModel):
    email: str
    password: str


class DemoLoginIn(BaseModel):
    role: str


class GoogleIn(BaseModel):
    session_id: str


class RegisterIn(BaseModel):
    company_name: str
    name: str
    email: str
    password: str


class ChangePasswordIn(BaseModel):
    current_password: Optional[str] = None
    new_password: str


def _meta(request: Request, **extra) -> dict:
    return {"ip": request.client.host if request.client else None, **extra}


async def session_payload(user: User, company: Company) -> dict:
    ctx = Ctx(user=user, company=company, sid="")
    return {
        "user": await serialize_user(company.id, user),
        "company": company_out(company),
        "capabilities": perms.capabilities(ctx),
        "must_change_password": user.must_change_password,
    }


def company_out(company: Company) -> dict:
    return {
        "id": company.id,
        "name": company.name,
        "timezone": company.timezone,
        "currency": company.currency,
        "country": company.country,
        "phone_prefix": company.phone_prefix,
        "distance_unit": company.distance_unit,
        "is_demo": company.is_demo,
        "ai_features": webscope.ai_features(company),
        "location_retention_days": tracking.settings_for(company)["location_retention_days"],
    }


async def open_session(user: User, method: str, request: Request) -> dict:
    expires_at = session_expiry()
    session = Session(sid=new_session_id(), user_id=user.id, company_id=user.company_id, method=method,
                      expires_at=expires_at)
    await db.sessions.insert_one(session.to_mongo())
    now = utcnow()
    await db.users.update_one(
        {"_id": user.to_mongo()["_id"]},
        {"$set": {"last_login_at": now, "failed_login_count": 0, "locked_until": None}},
    )
    user.last_login_at = now
    company = Company.from_mongo(await db.companies.find_one({"_id": to_oid(user.company_id)}))
    await audit.record(user.company_id, audit.LOGIN_SUCCESS, actor=audit.user_ref(user), target=audit.user_ref(user),
                       meta=_meta(request, method=method))
    return {
        "token": create_token(user.id, user.company_id, session.sid, expires_at),
        "expires_at": expires_at.isoformat(),
        **await session_payload(user, company),
    }


@router.post("/login")
async def login(body: LoginIn, request: Request):
    email = (body.email or "").strip().lower()
    user = User.from_mongo(await db.users.find_one({"email": email}))
    if user and user.role == "field_employee" and request.headers.get("x-client", "").lower() == "web":
        # REQ-237: the web dashboard sends X-Client: web; field employees use the mobile app
        raise HTTPException(status_code=403, detail="The web dashboard is for managers. Please use the FieldPilot mobile app.")
    if not user:
        await audit.record(None, audit.LOGIN_FAILURE, target={"type": "email", "id": email, "name": email},
                           meta=_meta(request, reason="unknown_email", method="password"))
        raise HTTPException(status_code=401, detail=INCORRECT)
    target = audit.user_ref(user)
    now = utcnow()
    locked_until = user.locked_until
    if locked_until and locked_until > now:
        await audit.record(user.company_id, audit.LOGIN_FAILURE, target=target,
                           meta=_meta(request, reason="locked", method="password"))
        raise HTTPException(status_code=429, detail=LOCKED)
    if not verify_password(body.password or "", user.password_hash):
        updated = await db.users.find_one_and_update(
            {"email": email}, {"$inc": {"failed_login_count": 1}}, return_document=ReturnDocument.AFTER
        )
        count = updated["failed_login_count"]
        if count >= MAX_FAILED_LOGINS:
            await db.users.update_one(
                {"email": email},
                {"$set": {"failed_login_count": 0, "locked_until": now + timedelta(minutes=LOCKOUT_MINUTES)}},
            )
        await audit.record(user.company_id, audit.LOGIN_FAILURE, target=target,
                           meta=_meta(request, reason="wrong_password", method="password", attempt=count))
        raise HTTPException(status_code=401, detail=INCORRECT)
    if user.status != "active":
        await audit.record(user.company_id, audit.LOGIN_FAILURE, target=target,
                           meta=_meta(request, reason="deactivated", method="password"))
        raise HTTPException(status_code=403, detail=DEACTIVATED)
    return await open_session(user, "password", request)


@router.get("/demo-accounts")
async def demo_accounts():
    company = await db.companies.find_one({"seed_key": DEMO_SEED_KEY}, {"_id": 1, "name": 1})
    if not company:
        return {"company": None, "accounts": []}
    accounts = []
    for role, email in DEMO_ACCOUNTS.items():
        doc = await db.users.find_one({"email": email}, {"name": 1, "role": 1})
        if doc:
            accounts.append({"role": role, "name": doc["name"], "email": email})
    return {"company": company["name"], "accounts": accounts}


@router.post("/demo-login")
async def demo_login(body: DemoLoginIn, request: Request):
    email = DEMO_ACCOUNTS.get(body.role)
    company = await db.companies.find_one({"seed_key": DEMO_SEED_KEY}, {"_id": 1})
    if not email or not company:
        raise HTTPException(status_code=404, detail="Demo account not available")
    user = User.from_mongo(await db.users.find_one({"email": email, "company_id": str(company["_id"])}))
    if not user:
        raise HTTPException(status_code=404, detail="Demo account not available")
    if user.status != "active":
        raise HTTPException(status_code=403, detail=DEACTIVATED)
    return await open_session(user, "demo", request)


@router.post("/google")
async def google_login(body: GoogleIn, request: Request):
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(os.environ["EMERGENT_AUTH_SESSION_URL"], headers={"X-Session-ID": body.session_id})
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Google sign-in is unavailable right now. Try again.")
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Google sign-in failed. Please try again.")
    email = (resp.json().get("email") or "").strip().lower()
    user = User.from_mongo(await db.users.find_one({"email": email})) if email else None
    if not user:
        await audit.record(None, audit.LOGIN_FAILURE, target={"type": "email", "id": email, "name": email},
                           meta=_meta(request, reason="no_account", method="google"))
        raise HTTPException(status_code=404, detail=NO_GOOGLE_ACCOUNT)
    if user.status != "active":
        await audit.record(user.company_id, audit.LOGIN_FAILURE, target=audit.user_ref(user),
                           meta=_meta(request, reason="deactivated", method="google"))
        raise HTTPException(status_code=403, detail=DEACTIVATED)
    if user.role == "field_employee" and request.headers.get("x-client", "").lower() == "web":
        raise HTTPException(status_code=403, detail="The web dashboard is for managers. Please use the FieldPilot mobile app.")
    return await open_session(user, "google", request)


@router.post("/register-company")
async def register_company(body: RegisterIn, request: Request):
    company_name, name = body.company_name.strip(), body.name.strip()
    if not company_name:
        raise bad("Enter your company name")
    if not name:
        raise bad("Enter your name")
    email = normalize_email(body.email)
    if len(body.password or "") < MIN_PASSWORD_LENGTH:
        raise bad(SHORT_PASSWORD)
    if await email_taken(email):
        raise bad("A user with this email already exists", 409)
    company = Company(name=company_name, permissions=perms.defaults())
    res = await db.companies.insert_one(company.to_mongo())
    company.id = str(res.inserted_id)
    user = User(company_id=company.id, name=name, email=email, role=SA, password_hash=hash_password(body.password))
    try:
        ures = await db.users.insert_one(user.to_mongo())
    except Exception:
        await db.companies.delete_one({"_id": res.inserted_id})
        raise bad("A user with this email already exists", 409)
    user.id = str(ures.inserted_id)
    await audit.record(company.id, audit.COMPANY_REGISTERED, actor=audit.user_ref(user),
                       target={"type": "company", "id": company.id, "name": company.name},
                       after={"name": company.name, "timezone": company.timezone, "currency": company.currency})
    return await open_session(user, "register", request)


@router.get("/me")
async def me(ctx: Ctx = Depends(get_ctx_any)):
    return await session_payload(ctx.user, ctx.company)


class PreferencesIn(BaseModel):
    theme: str


@router.put("/me/preferences")
async def set_preferences(body: PreferencesIn, ctx: Ctx = Depends(get_ctx_any)):
    """REQ-240: theme shared by web and mobile."""
    if body.theme not in ("system", "light", "dark"):
        raise HTTPException(status_code=400, detail="Theme must be system, light or dark")
    await db.users.update_one({"_id": to_oid(ctx.user_id)}, {"$set": {"theme": body.theme}})
    return {"theme": body.theme}


@router.post("/logout")
async def logout(request: Request, ctx: Ctx = Depends(get_ctx_any)):
    await db.sessions.delete_one({"sid": ctx.sid})
    await db.push_tokens.delete_many({"user_id": ctx.user_id, "sid": ctx.sid})  # REQ-283
    await audit.record(ctx.company_id, audit.LOGOUT, actor=ctx.actor(), target=audit.user_ref(ctx.user),
                       meta=_meta(request))
    return {"ok": True}


@router.post("/change-password")
async def change_password(body: ChangePasswordIn, request: Request, ctx: Ctx = Depends(get_ctx_any)):
    user = ctx.user
    if not user.must_change_password and not verify_password(body.current_password or "", user.password_hash):
        raise bad("Current password is incorrect")
    if len(body.new_password or "") < MIN_PASSWORD_LENGTH:
        raise bad(SHORT_PASSWORD)
    if verify_password(body.new_password, user.password_hash):
        raise bad("Choose a password different from your current one")
    await db.users.update_one(
        {"_id": user.to_mongo()["_id"]},
        {"$set": {"password_hash": hash_password(body.new_password), "must_change_password": False,
                  "updated_at": utcnow()}},
    )
    await db.sessions.delete_many({"user_id": user.id, "sid": {"$ne": ctx.sid}})
    await audit.record(ctx.company_id, audit.PASSWORD_CHANGED, actor=ctx.actor(), target=audit.user_ref(user),
                       meta=_meta(request, forced=user.must_change_password))
    user.must_change_password = False
    return await session_payload(user, ctx.company)
