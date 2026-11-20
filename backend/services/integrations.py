"""Phase 8 integrations (REQ-378..387): WhatsApp Cloud API channel + Google Calendar one-way sync.

Both are built fully but stay OFF until connected: WhatsApp needs the Admin's Meta credentials (stored encrypted,
never returned), Google Calendar needs GOOGLE_OAUTH_CLIENT_ID / GOOGLE_OAUTH_CLIENT_SECRET in the backend env.
"""
import base64
import hashlib
import hmac
import logging
import os
import re
from datetime import timedelta
from typing import Optional
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from core.db import db
from core.models import utcnow
from services.crm import to_oid

log = logging.getLogger("integrations")
GRAPH = "https://graph.facebook.com/v21.0"
WA_CATEGORIES = ("urgent", "follow_ups", "alerts", "summaries")
PHONE_RE = re.compile(r"^\+91[6-9]\d{9}$")
GCAL_SCOPE = "https://www.googleapis.com/auth/calendar.events"
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE = "https://oauth2.googleapis.com/revoke"
GCAL_EVENTS = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
RECONNECT = "Reconnect Google Calendar"


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("fp-int:" + os.environ["JWT_SECRET"]).encode()).digest()))


def enc(v: str) -> str:
    return _fernet().encrypt(v.encode()).decode()


def dec(v: Optional[str]) -> Optional[str]:
    if not v:
        return None
    try:
        return _fernet().decrypt(v.encode()).decode()
    except InvalidToken:
        return None


def mask(v: Optional[str]) -> Optional[str]:
    return None if not v else ("•" * 6 + v[-4:])


# ---------------- WhatsApp ----------------
async def wa_config(company_id: str) -> Optional[dict]:
    c = await db.integrations.find_one({"company_id": company_id, "type": "whatsapp"})
    if not c or not c.get("enabled"):
        return None
    return {**c, "access_token": dec(c.get("access_token_enc"))}


def wa_out(c: Optional[dict]) -> dict:
    c = c or {}
    return {"connected": bool(c.get("enabled")), "phone_number_id": c.get("phone_number_id"), "waba_id": c.get("waba_id"),
            "access_token": mask(dec(c.get("access_token_enc"))), "templates": c.get("templates") or {},
            "last_test": c.get("last_test")}


async def wa_post(phone_number_id: str, token: str, payload: dict) -> tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=15) as cli:
            r = await cli.post(f"{GRAPH}/{phone_number_id}/messages", json=payload, headers={"Authorization": f"Bearer {token}"})
        if r.status_code < 300:
            return True, (r.json().get("messages") or [{}])[0].get("id", "sent")
        return False, f"{r.status_code}: {(r.json().get('error') or {}).get('message', r.text)[:200]}"
    except Exception as exc:  # network / provider down → logged on the delivery record
        return False, str(exc)[:200]


async def wa_test(phone_number_id: str, token: str) -> tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=15) as cli:
            r = await cli.get(f"{GRAPH}/{phone_number_id}", params={"fields": "display_phone_number,verified_name"},
                              headers={"Authorization": f"Bearer {token}"})
        if r.status_code < 300:
            j = r.json()
            return True, f"Connected: {j.get('verified_name', '')} {j.get('display_phone_number', '')}".strip()
        return False, (r.json().get("error") or {}).get("message", "Connection failed")[:200]
    except Exception as exc:
        return False, f"Connection failed: {str(exc)[:150]}"


async def wa_deliver(n: dict, user: dict, category: str) -> str:
    """Returns the delivery status string; never raises."""
    cfg = await wa_config(n["company_id"])
    if not cfg:
        return "not_connected"
    wa = user.get("whatsapp") or {}
    if not wa.get("opt_in") or not PHONE_RE.match(wa.get("phone") or ""):
        return "not_opted_in"
    tpl = (cfg.get("templates") or {}).get(category)
    if not tpl:
        return "no_template"
    body = (n.get("body") or "").strip()
    params = [{"type": "text", "text": n["title"][:900]}, {"type": "text", "text": (body or "-")[:900]}]
    ok, info = await wa_post(cfg["phone_number_id"], cfg["access_token"], {
        "messaging_product": "whatsapp", "to": wa["phone"].lstrip("+"), "type": "template",
        "template": {"name": tpl, "language": {"code": cfg.get("language") or "en"}, "components": [{"type": "body", "parameters": params}]}})
    await db.deliveries.update_one({"notification_id": str(n["_id"]), "channel": "whatsapp"}, {"$set": {"provider_info": info}})
    return "sent" if ok else "failed"


# ---------------- Google Calendar ----------------
def gcal_configured() -> bool:
    return bool(os.environ.get("GOOGLE_OAUTH_CLIENT_ID") and os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET"))


def redirect_uri() -> str:
    return os.environ.get("GOOGLE_OAUTH_REDIRECT_URI") or (os.environ.get("APP_PUBLIC_URL", "").rstrip("/") + "/api/integrations/google-calendar/callback")


def state_for(user_id: str) -> str:
    sig = hmac.new(os.environ["JWT_SECRET"].encode(), f"gcal:{user_id}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{user_id}.{sig}"


def verify_state(state: str) -> Optional[str]:
    uid, _, _sig = (state or "").partition(".")
    return uid if uid and hmac.compare_digest(state_for(uid), state) else None


def auth_url(user_id: str) -> str:
    return GOOGLE_AUTH + "?" + urlencode({"client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"], "redirect_uri": redirect_uri(),
                                         "response_type": "code", "scope": GCAL_SCOPE, "access_type": "offline", "prompt": "consent",
                                         "include_granted_scopes": "true", "state": state_for(user_id)})


async def exchange_code(code: str) -> dict:
    async with httpx.AsyncClient(timeout=15) as cli:
        r = await cli.post(GOOGLE_TOKEN, data={"code": code, "client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"],
                                               "client_secret": os.environ["GOOGLE_OAUTH_CLIENT_SECRET"], "redirect_uri": redirect_uri(),
                                               "grant_type": "authorization_code"})
    r.raise_for_status()
    return r.json()


async def access_token(link: dict) -> Optional[str]:
    """Refresh the access token; on invalid_grant mark the link expired ("Reconnect Google Calendar")."""
    if link.get("access_token_enc") and link.get("expires_at") and link["expires_at"] > utcnow() + timedelta(minutes=2):
        return dec(link["access_token_enc"])
    rt = dec(link.get("refresh_token_enc"))
    if not rt:
        await db.calendar_links.update_one({"_id": link["_id"]}, {"$set": {"status": "expired"}})
        return None
    async with httpx.AsyncClient(timeout=15) as cli:
        r = await cli.post(GOOGLE_TOKEN, data={"client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"], "client_secret": os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
                                               "refresh_token": rt, "grant_type": "refresh_token"})
    if r.status_code >= 400:
        await db.calendar_links.update_one({"_id": link["_id"]}, {"$set": {"status": "expired", "error": r.text[:200]}})
        return None
    j = r.json()
    await db.calendar_links.update_one({"_id": link["_id"]}, {"$set": {"access_token_enc": enc(j["access_token"]),
                                                                       "expires_at": utcnow() + timedelta(seconds=int(j.get("expires_in", 3600)))}})
    return j["access_token"]


async def revoke(link: dict) -> None:
    tok = dec(link.get("refresh_token_enc")) or dec(link.get("access_token_enc"))
    if tok:
        try:
            async with httpx.AsyncClient(timeout=10) as cli:
                await cli.post(GOOGLE_REVOKE, params={"token": tok})
        except Exception as exc:
            log.warning("revoke failed: %s", exc)


def event_body(m: dict) -> dict:
    return {"summary": f"{m['customer_name']} — {m.get('purpose') or 'Visit'}", "location": m.get("address") or m.get("site_name") or "",
            "description": f"FieldPilot visit · {m.get('site_name') or ''}\nPriority: {m.get('priority')}\nTiming: {m.get('timing')}",
            "start": {"dateTime": m["start_at"].isoformat().replace("+00:00", "Z") if m["start_at"].tzinfo else m["start_at"].isoformat() + "Z"},
            "end": {"dateTime": m["end_at"].isoformat().replace("+00:00", "Z") if m["end_at"].tzinfo else m["end_at"].isoformat() + "Z"},
            "extendedProperties": {"private": {"fieldpilot_meeting_id": str(m["_id"])}}}


async def _gcall(method: str, url: str, token: str, json_body: Optional[dict] = None) -> int:
    async with httpx.AsyncClient(timeout=15) as cli:
        r = await cli.request(method, url, json=json_body, headers={"Authorization": f"Bearer {token}"})
    if r.status_code < 300 and method == "POST":
        return r.json().get("id")
    return r.status_code


async def sync_user(link: dict, sender=None) -> dict:
    """One-way: FieldPilot → Google. Creates/updates/deletes so the calendar mirrors the user's live meetings.
    `sender` is injectable for tests (method, url, token, body) → id/status."""
    call = sender or _gcall
    token = await access_token(link) if sender is None else "test-token"
    if not token:
        return {"status": "expired"}
    since = (utcnow() - timedelta(days=1)).date().isoformat()
    ms = {str(m["_id"]): m async for m in db.meetings.find({"employee_id": link["user_id"], "date": {"$gte": since},
                                                             "status": {"$nin": ["cancelled"]}})}
    maps = {e["meeting_id"]: e async for e in db.calendar_events.find({"user_id": link["user_id"]})}
    created = updated = deleted = 0
    for mid, m in ms.items():
        e = maps.get(mid)
        if not e:
            eid = await call("POST", GCAL_EVENTS, token, event_body(m))
            if isinstance(eid, str):
                await db.calendar_events.insert_one({"user_id": link["user_id"], "meeting_id": mid, "event_id": eid, "synced_at": utcnow()})
                created += 1
        elif m["updated_at"] > e["synced_at"]:
            await call("PATCH", f"{GCAL_EVENTS}/{e['event_id']}", token, event_body(m))
            await db.calendar_events.update_one({"_id": e["_id"]}, {"$set": {"synced_at": utcnow()}})
            updated += 1
    for mid, e in maps.items():
        if mid not in ms:  # cancelled, deleted or reassigned away
            m = await db.meetings.find_one({"_id": to_oid(mid)}, {"date": 1})
            if m and m["date"] < since:
                continue  # just aged out of the window; keep the past event
            await call("DELETE", f"{GCAL_EVENTS}/{e['event_id']}", token)
            await db.calendar_events.delete_one({"_id": e["_id"]})
            deleted += 1
    await db.calendar_links.update_one({"_id": link["_id"]}, {"$set": {"last_sync": utcnow()}})
    return {"status": "ok", "created": created, "updated": updated, "deleted": deleted}


async def sync_all() -> None:
    """Background job (every minute) — meeting changes reach Google within ~1 min (Q-63)."""
    if not gcal_configured():
        return
    async for link in db.calendar_links.find({"status": "connected"}):
        try:
            await sync_user(link)
        except Exception as exc:
            log.warning("calendar sync failed for %s: %s", link["user_id"], exc)
