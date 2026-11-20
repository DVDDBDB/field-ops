"""Phase 7 delivery channels: per-category preferences, Expo push (FCM/APNs) and Resend email.

Every event is stored in-app first (services.notify); this module fans it out to push/email
once per (notification, channel) — the unique `deliveries` index makes duplicates impossible (Q-49).
The push sender is injectable (`set_push_sender`) so tests can assert sends without devices.
"""
import asyncio
import hashlib
import hmac
import ipaddress
import logging
import os
import re
from html import escape
from html.parser import HTMLParser
from typing import Awaitable, Callable, Optional
from urllib.parse import urlparse

import httpx
from pymongo.errors import DuplicateKeyError

from core.db import db
from core.models import utcnow
from services.crm import to_oid

log = logging.getLogger("channels")

CATEGORIES = {
    "meetings": "Meetings & schedule changes",
    "urgent": "Urgent assignments",
    "follow_ups": "Follow-ups & reminders",
    "alerts": "Alerts & escalations",
    "summaries": "Daily summaries",
}
KIND_CATEGORY = {
    "meeting_assigned": "meetings", "meeting_reassigned": "meetings", "meeting_rescheduled": "meetings",
    "meeting_cancelled": "meetings", "next_visit": "meetings", "fixed_at_risk": "meetings",
    "plan_approved": "meetings", "plan_approved_with_changes": "meetings", "plan_changes_requested": "meetings",
    "urgent_assigned": "urgent", "urgent_accepted": "urgent", "urgent_declined": "urgent",
    "follow_up_due": "follow_ups", "follow_up_overdue": "follow_ups",
    "alert": "alerts", "escalation": "alerts", "nudge": "alerts", "predictive": "alerts",
    "summary": "summaries",
}
# REQ-285: in-app + push everywhere; email only for Daily summaries and Escalations.
DEFAULT_PREFS = {c: {"push": True, "email": c in ("summaries", "alerts")} for c in CATEGORIES}
WHATSAPP_CATEGORIES = ("urgent", "follow_ups", "alerts", "summaries")  # Phase 8 REQ-380; off until the user opts in
for _c in WHATSAPP_CATEGORIES:
    DEFAULT_PREFS[_c]["whatsapp"] = False
EMAIL_ONLY_KINDS = {"alerts": {"escalation"}}  # inside "alerts", only escalations are emailed


def category_of(kind: str) -> str:
    return KIND_CATEGORY.get(kind, "meetings")


def prefs_for(user: dict) -> dict:
    cur = user.get("notification_prefs") or {}
    return {c: {**DEFAULT_PREFS[c], **(cur.get(c) or {})} for c in CATEGORIES}


def prefs_out(user: dict) -> dict:
    p = prefs_for(user)
    return {"categories": [{"key": c, "label": CATEGORIES[c], "in_app": True, "whatsapp_available": c in WHATSAPP_CATEGORIES, **p[c]}
                           for c in CATEGORIES],
            "note": "In-app notifications are always kept so nothing is lost."}


# ---------------- Push (Expo Push API → FCM / APNs) ----------------
EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
PushSender = Callable[[list[dict]], Awaitable[list[dict]]]


async def expo_send(messages: list[dict]) -> list[dict]:
    """Returns one ticket per message: {"status": "ok"|"error", "details": {"error": "DeviceNotRegistered"}}."""
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(EXPO_PUSH_URL, json=messages, headers={"Accept": "application/json"})
    r.raise_for_status()
    return r.json().get("data") or []


async def capture_send(messages: list[dict], company_id: str = "") -> list[dict]:
    """Test sender: records messages; tokens containing 'invalid' behave like dead devices."""
    out = []
    for m in messages:
        dead = "invalid" in m["to"].lower()
        await db.push_outbox.insert_one({**m, "company_id": company_id, "at": utcnow(), "result": "DeviceNotRegistered" if dead else "ok"})
        out.append({"status": "error", "message": "not registered", "details": {"error": "DeviceNotRegistered"}} if dead else {"status": "ok"})
    return out


# Test capture mode is stored per company in `test_modes` (survives reloads, never global).
async def set_push_sender(company_id: str, mode: str) -> None:
    await db.test_modes.update_one({"_id": company_id}, {"$set": {"push_capture": mode == "capture"}}, upsert=True)


async def push_mode(company_id: str) -> str:
    m = await db.test_modes.find_one({"_id": company_id})
    return "capture" if m and m.get("push_capture") else "expo"


def deep_link(link: Optional[dict]) -> Optional[str]:
    """REQ-288: app path the mobile client opens on tap."""
    if not link:
        return None
    t, i = link.get("type"), link.get("id")
    return {"meeting": f"/meeting/{i}", "plan": f"/plan?employee={i}&date={link.get('date') or ''}",
            "follow_up": "/follow-ups", "alert": f"/alert/{i}", "summary": f"/summary/{i}",
            "customer": f"/customer/{i}"}.get(t)


async def _push(n: dict, tokens: list[dict]) -> str:
    msgs = [{"to": t["token"], "title": n["title"], "body": n.get("body") or "", "sound": "default",
             "data": {"notification_id": str(n["_id"]), "kind": n["kind"], "link": n.get("link"), "url": deep_link(n.get("link"))}}
            for t in tokens]
    try:
        captured = await push_mode(n["company_id"]) == "capture"
        tickets = await (capture_send(msgs, n["company_id"]) if captured else expo_send(msgs))
    except Exception as exc:  # REQ-286: in-app record already exists; nothing is lost
        log.warning("push failed: %s", exc)
        return "failed"
    ok = 0
    for t, tk in zip(tokens, tickets):
        if tk.get("status") == "ok":
            ok += 1
        elif (tk.get("details") or {}).get("error") in ("DeviceNotRegistered", "InvalidCredentials") or "not registered" in (tk.get("message") or "").lower():
            await db.push_tokens.delete_one({"token": t["token"]})  # REQ-286: drop dead token
    return "sent" if ok else "failed"


# ---------------- Email (Resend via Emergent-managed proxy) ----------------
EMAIL_BASE_URL = "https://integrations.emergentagent.com"
_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)
SUPPRESSED_DOMAINS = ("acme-demo.in", "example.com", "example.org", "test.com")


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan()
    scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} ≠ real link host {real!r} (G3)")


async def send_email(*, to: str, subject: str, html: str) -> Optional[str]:
    _assert_safe_email(subject, html)
    payload = {"to": [to], "subject": subject, "html": html, "from_name": os.environ["EMAIL_FROM_NAME"]}
    if os.environ.get("EMAIL_REPLY_TO"):
        payload["contact_email"] = os.environ["EMAIL_REPLY_TO"]
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{EMAIL_BASE_URL}/api/v1/email/send", headers={"X-Email-Key": os.environ["EMERGENT_EMAIL_KEY"]}, json=payload)
    if resp.status_code >= 400:
        try:
            code = resp.json().get("code", "")
        except ValueError:
            code = ""
        log.warning("Email send refused %s %s", resp.status_code, code or resp.text[:200])
        raise RuntimeError(code or f"http {resp.status_code}")
    return resp.json().get("id")


def unsubscribe_token(user_id: str, category: str) -> str:
    sig = hmac.new(os.environ["JWT_SECRET"].encode(), f"unsub:{user_id}:{category}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{user_id}.{category}.{sig}"


def verify_unsubscribe(token: str) -> Optional[tuple[str, str]]:
    try:
        uid, cat, sig = token.split(".")
    except ValueError:
        return None
    if cat not in CATEGORIES or not hmac.compare_digest(unsubscribe_token(uid, cat), token):
        return None
    return uid, cat


def app_url(path: str = "/") -> str:
    return os.environ["PUBLIC_APP_URL"].rstrip("/") + path


def email_html(company_name: str, title: str, lines: list[str], user_id: str, category: str,
               table: Optional[list[list[str]]] = None) -> str:
    """Table-based, inline-CSS template (Gmail web + mobile safe, Q-55)."""
    rows = "".join(f'<p style="margin:0 0 10px;font-size:15px;line-height:22px;color:#1F2937">{escape(x)}</p>' for x in lines)
    grid = ""
    if table:
        head, *body = table
        th = "".join(f'<td style="padding:6px 8px;font-size:12px;font-weight:bold;color:#374151;border-bottom:1px solid #E5E7EB">{escape(c)}</td>' for c in head)
        tb = "".join("<tr>" + "".join(f'<td style="padding:6px 8px;font-size:13px;color:#1F2937;border-bottom:1px solid #F3F4F6">{escape(str(c))}</td>' for c in r) + "</tr>" for r in body)
        grid = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:8px 0 16px"><tr>{th}</tr>{tb}</table>'
    unsub = app_url(f"/api/email/unsubscribe?t={unsubscribe_token(user_id, category)}")
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F3F4F6;padding:16px 0">'
        '<tr><td align="center"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:600px;background:#FFFFFF;border-radius:8px;font-family:Arial,Helvetica,sans-serif">'
        f'<tr><td style="padding:20px 24px;background:#0F766E;border-radius:8px 8px 0 0;color:#FFFFFF;font-size:13px">{escape(company_name)}</td></tr>'
        f'<tr><td style="padding:24px"><h1 style="margin:0 0 16px;font-size:20px;line-height:26px;color:#111827">{escape(title)}</h1>{rows}{grid}'
        f'<table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="background:#0F766E;border-radius:6px">'
        f'<a href="{escape(app_url("/"))}" style="display:inline-block;padding:10px 18px;color:#FFFFFF;font-size:14px;text-decoration:none">Open FieldPilot</a>'
        '</td></tr></table></td></tr>'
        f'<tr><td style="padding:16px 24px;font-size:12px;line-height:18px;color:#6B7280;border-top:1px solid #E5E7EB">'
        f'Sent by FieldPilot AI for {escape(company_name)}. We never ask for your password by email.<br>'
        f'<a href="{escape(unsub)}" style="color:#6B7280">Unsubscribe from {escape(CATEGORIES[category])} emails</a></td></tr>'
        '</table></td></tr></table>')


# ---------------- Fan-out ----------------
async def _claim(nid, channel: str) -> bool:
    try:
        await db.deliveries.insert_one({"notification_id": str(nid), "channel": channel, "status": "pending", "at": utcnow()})
        return True
    except DuplicateKeyError:
        return False


async def _mark(nid, channel: str, status: str) -> None:
    await db.deliveries.update_one({"notification_id": str(nid), "channel": channel}, {"$set": {"status": status, "done_at": utcnow()}})


async def deliver(n: dict) -> dict:
    """Push + email for one stored notification, per the recipient's preferences. Idempotent."""
    user = await db.users.find_one({"_id": to_oid(n["user_id"])})
    if not user or user.get("status") != "active":
        return {}
    cat = category_of(n["kind"])
    p = prefs_for(user)[cat]
    result = {}
    if p["push"] and await _claim(n["_id"], "push"):
        tokens = await db.push_tokens.find({"user_id": n["user_id"]}).to_list(20)
        status = await _push(n, tokens) if tokens else "no_device"
        await _mark(n["_id"], "push", status)
        result["push"] = status
    allowed_kind = cat not in EMAIL_ONLY_KINDS or n["kind"] in EMAIL_ONLY_KINDS[cat]
    if (n.get("data") or {}).get("no_email"):
        allowed_kind = False
    if p["email"] and allowed_kind and await _claim(n["_id"], "email"):
        email = (user.get("email") or "").lower()
        if not email or email.split("@")[-1] in SUPPRESSED_DOMAINS:
            status = "suppressed_demo_address"
        else:
            comp = await db.companies.find_one({"_id": to_oid(n["company_id"])}, {"name": 1})
            lines = [x for x in (n.get("data") or {}).get("email_lines", [n.get("body") or ""]) if x]
            try:
                await send_email(to=email, subject=n["title"], html=email_html((comp or {}).get("name", ""), n["title"], lines,
                                                                               n["user_id"], cat, (n.get("data") or {}).get("email_table")))
                status = "sent"
            except Exception as exc:
                log.warning("email failed: %s", exc)
                status = "failed"
        await _mark(n["_id"], "email", status)
        result["email"] = status
    if p.get("whatsapp") and cat in WHATSAPP_CATEGORIES and await _claim(n["_id"], "whatsapp"):
        from services import integrations
        status = await integrations.wa_deliver(n, user, cat)
        await _mark(n["_id"], "whatsapp", status)
        result["whatsapp"] = status
    return result


def schedule(n: dict) -> None:
    """Fire-and-forget fan-out so API calls never wait on providers."""
    asyncio.get_event_loop().create_task(_safe(n))


async def _safe(n: dict) -> None:
    try:
        await deliver(n)
    except Exception as exc:
        log.exception("delivery failed: %s", exc)
