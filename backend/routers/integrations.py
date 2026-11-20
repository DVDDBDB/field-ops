"""Phase 8 integrations API: Settings → Integrations (WhatsApp), per-user WhatsApp opt-in and Google Calendar connect."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, require_roles
from core.models import ADMIN, SA, utcnow
from services import audit
from services import integrations as I
from services.crm import to_oid
from services.people import bad

router = APIRouter(tags=["integrations"])


class WhatsAppIn(BaseModel):
    phone_number_id: str
    waba_id: str
    access_token: Optional[str] = None  # omit to keep the stored token
    templates: dict[str, str] = {}
    language: str = "en"


@router.get("/integrations")
async def status(ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    wa = await db.integrations.find_one({"company_id": ctx.company_id, "type": "whatsapp"})
    return {"whatsapp": I.wa_out(wa), "whatsapp_categories": list(I.WA_CATEGORIES),
            "google_calendar": {"configured": I.gcal_configured(), "connected_users": await db.calendar_links.count_documents(
                {"company_id": ctx.company_id, "status": "connected"})}}


@router.put("/integrations/whatsapp")
async def save_whatsapp(body: WhatsAppIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    cur = await db.integrations.find_one({"company_id": ctx.company_id, "type": "whatsapp"}) or {}
    if not body.access_token and not cur.get("access_token_enc"):
        raise bad("Enter the access token")
    bad_keys = [k for k in body.templates if k not in I.WA_CATEGORIES]
    if bad_keys:
        raise bad(f"Unknown template category: {bad_keys[0]}")
    upd = {"phone_number_id": body.phone_number_id.strip(), "waba_id": body.waba_id.strip(), "templates": body.templates,
           "language": body.language, "enabled": False, "updated_at": utcnow()}  # connected only after a successful test
    if body.access_token:
        upd["access_token_enc"] = I.enc(body.access_token.strip())
    await db.integrations.update_one({"company_id": ctx.company_id, "type": "whatsapp"}, {"$set": upd}, upsert=True)
    await audit.record(ctx.company_id, audit.SETTINGS_HR, actor=ctx.actor(), target={"type": "integration", "id": "whatsapp"},
                       after={"phone_number_id": upd["phone_number_id"], "templates": body.templates, "token_changed": bool(body.access_token)})
    return I.wa_out(await db.integrations.find_one({"company_id": ctx.company_id, "type": "whatsapp"}))


@router.post("/integrations/whatsapp/test")
async def test_whatsapp(ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    cfg = await db.integrations.find_one({"company_id": ctx.company_id, "type": "whatsapp"})
    if not cfg:
        raise bad("Save the WhatsApp settings first")
    ok, msg = await I.wa_test(cfg["phone_number_id"], I.dec(cfg.get("access_token_enc")) or "")
    await db.integrations.update_one({"_id": cfg["_id"]}, {"$set": {"enabled": ok, "last_test": {"ok": ok, "message": msg, "at": utcnow().isoformat()}}})
    return {"ok": ok, "message": msg}


@router.delete("/integrations/whatsapp")
async def disconnect_whatsapp(ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    await db.integrations.delete_one({"company_id": ctx.company_id, "type": "whatsapp"})
    return {"ok": True}


class WaOptIn(BaseModel):
    phone: str
    opt_in: bool


@router.get("/me/whatsapp")
async def my_whatsapp(ctx: Ctx = Depends(get_ctx)):
    u = await db.users.find_one({"_id": to_oid(ctx.user_id)})
    wa = u.get("whatsapp") or {}
    return {"available": bool(await I.wa_config(ctx.company_id)), "phone": wa.get("phone") or u.get("phone"), "opt_in": bool(wa.get("opt_in"))}


@router.put("/me/whatsapp")
async def set_whatsapp(body: WaOptIn, ctx: Ctx = Depends(get_ctx)):
    phone = body.phone.replace(" ", "").replace("-", "")
    if (body.opt_in or phone) and not I.PHONE_RE.match(phone):
        raise bad("Enter an Indian mobile number starting with +91")
    await db.users.update_one({"_id": to_oid(ctx.user_id)}, {"$set": {"whatsapp": {"phone": phone, "opt_in": body.opt_in,
                                                                                   "opt_in_at": utcnow() if body.opt_in else None}}})
    return await my_whatsapp(ctx)


# ---------------- Google Calendar ----------------
def gcal_out(link: Optional[dict]) -> dict:
    st = (link or {}).get("status")
    return {"configured": I.gcal_configured(), "connected": st == "connected", "status": st or "disconnected",
            "message": I.RECONNECT if st == "expired" else None, "email": (link or {}).get("email"),
            "last_sync": link["last_sync"].isoformat() if link and link.get("last_sync") else None}


@router.get("/me/google-calendar")
async def gcal_status(ctx: Ctx = Depends(get_ctx)):
    return gcal_out(await db.calendar_links.find_one({"user_id": ctx.user_id}))


@router.post("/me/google-calendar/connect")
async def gcal_connect(ctx: Ctx = Depends(get_ctx)):
    if not I.gcal_configured():
        raise bad("Google Calendar isn't set up for your company yet")
    return {"auth_url": I.auth_url(ctx.user_id)}


@router.get("/integrations/google-calendar/callback", response_class=HTMLResponse)
async def gcal_callback(code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None):
    uid = I.verify_state(state or "")
    page = '<html><body style="font-family:sans-serif;padding:32px"><h2>{}</h2><p>You can close this window and return to FieldPilot.</p></body></html>'
    if not uid or error or not code:
        return HTMLResponse(page.format("Google Calendar not connected"), status_code=400)
    user = await db.users.find_one({"_id": to_oid(uid)})
    try:
        tok = await I.exchange_code(code)
    except Exception:
        return HTMLResponse(page.format("Google Calendar not connected"), status_code=400)
    from datetime import timedelta
    await db.calendar_links.update_one({"user_id": uid}, {"$set": {
        "user_id": uid, "company_id": user["company_id"], "status": "connected", "connected_at": utcnow(),
        "refresh_token_enc": I.enc(tok["refresh_token"]) if tok.get("refresh_token") else None,
        "access_token_enc": I.enc(tok["access_token"]), "expires_at": utcnow() + timedelta(seconds=int(tok.get("expires_in", 3600)))}}, upsert=True)
    return HTMLResponse(page.format("Google Calendar connected"))


@router.post("/me/google-calendar/disconnect")
async def gcal_disconnect(ctx: Ctx = Depends(get_ctx)):
    link = await db.calendar_links.find_one({"user_id": ctx.user_id})
    if not link:
        raise HTTPException(status_code=404, detail="Google Calendar isn't connected")
    await I.revoke(link)
    await db.calendar_links.delete_one({"_id": link["_id"]})
    await db.calendar_events.delete_many({"user_id": ctx.user_id})
    return gcal_out(None)
