"""In-app notifications (Phase 5).

One event -> one stored notification per recipient + a realtime push over the
existing WebSocket. `channels` and `kind` are kept so Phase 7 can fan the same
events out to push/email without changing the callers.
"""
from typing import Optional

from pymongo.errors import DuplicateKeyError

from core.db import db
from core.models import utcnow
from core.realtime import hub
from services import geo
from services.crm import iso


def out(n: dict, tz: str) -> dict:
    return {"id": str(n["_id"]), "kind": n["kind"], "title": n["title"], "body": n.get("body", ""),
            "link": n.get("link"), "actions": n.get("actions") or [], "data": n.get("data") or {},
            "read": bool(n.get("read_at")), "created_at": iso(n["created_at"]),
            "date": geo.local_date(tz, n["created_at"]), "time": geo.hhmm(tz, n["created_at"])}


async def unread(user_id: str) -> int:
    return await db.notifications.count_documents({"user_id": user_id, "read_at": None})


async def send(company_id: str, user_id: Optional[str], kind: str, title: str, body: str = "",
               link: Optional[dict] = None, actions: Optional[list[str]] = None, data: Optional[dict] = None,
               dedupe: Optional[str] = None, tz: str = "Asia/Kolkata") -> bool:
    """Store + push. Returns False when `dedupe` was already used (REQ-235)."""
    if not user_id:
        return False
    doc = {"company_id": company_id, "user_id": user_id, "kind": kind, "title": title, "body": body,
           "link": link, "actions": actions or [], "data": data or {}, "channels": ["in_app"],
           "read_at": None, "created_at": utcnow()}
    if dedupe:
        doc["dedupe_key"] = dedupe
    try:
        res = await db.notifications.insert_one(doc)
    except DuplicateKeyError:
        return False
    doc["_id"] = res.inserted_id
    from services import channels  # Phase 7: push/email fan-out per preferences; in-app record already stored
    channels.schedule(doc)
    await hub.to_user(company_id, user_id, {"type": "notification", "notification": out(doc, tz), "unread": await unread(user_id)})
    return True


async def resolve_actions(company_id: str, meeting_id: str) -> None:
    """Urgent Accept/Can't take it buttons disappear once answered."""
    await db.notifications.update_many({"company_id": company_id, "link.id": meeting_id, "kind": "urgent_assigned"},
                                       {"$set": {"actions": [], "read_at": utcnow()}})


# ---- "New visit" notifications (Phase 7): one per meeting, grouped per employee inside bulk operations ----
import contextvars  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
from datetime import date as _date  # noqa: E402

_BATCH: contextvars.ContextVar = contextvars.ContextVar("new_visit_batch", default=None)


def visit_label(m: dict) -> str:
    return f"{m['customer_name']} at {m['start_time']}, {_date.fromisoformat(m['date']).strftime('%d %b')}"


async def new_visit(company_id: str, user_id: str, m: dict, tz: str, body: str = "") -> None:
    batch = _BATCH.get()
    if batch is not None:
        batch.setdefault(user_id, []).append(m)
        return
    await send(company_id, user_id, "meeting_assigned", f"New visit: {visit_label(m)}", body or m.get("purpose", ""),
               link={"type": "meeting", "id": str(m["_id"])}, tz=tz)


@asynccontextmanager
async def grouped_new_visits(company_id: str, tz: str):
    """Imports / bulk assign: one notification per employee ("5 new visits added")."""
    token = _BATCH.set({})
    try:
        yield
    finally:
        batch = _BATCH.get()
        _BATCH.reset(token)
        for uid, ms in batch.items():
            if len(ms) == 1:
                await new_visit(company_id, uid, ms[0], tz)
                continue
            ms.sort(key=lambda m: m["start_at"])
            more = f" and {len(ms) - 3} more" if len(ms) > 3 else ""
            await send(company_id, uid, "meeting_assigned", f"{len(ms)} new visits added",
                       "; ".join(visit_label(m) for m in ms[:3]) + more,
                       link={"type": "plan", "id": uid, "date": ms[0]["date"]}, tz=tz)
