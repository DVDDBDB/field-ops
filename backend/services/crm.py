"""Customers & site visits domain: scoping, serializers and missed-visit detection.

Meeting documents are designed for Phase 4: `sequence`, `eta_at`, `recurrence_id` and
`carried_from_id` already exist (null) so route planning/recurrence need no migration.
"""
import re
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException

from core.db import db
from core.deps import Ctx, to_oid
from core.models import ADMIN, FE, RM, SA, Company, utcnow
from services import geo, storage
from services import tracking as tr
from services.visibility import visible_user_ids

STATUSES = {"lead": "Lead", "active": "Active", "on_hold": "On hold", "inactive": "Inactive"}
DEFAULT_CATEGORIES = ["Retail", "Distributor", "Corporate", "Government", "Healthcare"]
PRIORITIES = {"urgent": "Urgent", "high": "High", "medium": "Medium", "low": "Low"}
MEETING_STATUSES = {
    "planned": "Planned", "in_progress": "In progress", "report_pending": "Report pending",
    "completed": "Completed", "missed": "Missed", "cancelled": "Cancelled",
}
OUTCOMES = {
    "interested": "Interested", "order_placed": "Order placed", "follow_up_needed": "Follow-up needed",
    "issue_resolved": "Issue resolved", "not_interested": "Not interested", "other": "Other",
}
FOLLOW_UP_STATUSES = {"open": "Open", "in_progress": "In progress", "done": "Done", "cancelled": "Cancelled"}
FILE_LIMITS = {"photo": 10 * 1024 * 1024, "document": 20 * 1024 * 1024, "voice": 30 * 1024 * 1024}
VOICE_MAX_S = 600
PHONE_RE = re.compile(r"^\+91[6-9]\d{9}$")


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def categories_for(company: Company) -> list[str]:
    return company.crm_categories if company.crm_categories is not None else list(DEFAULT_CATEGORIES)


def size_label(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    return f"{max(1, round(n / 1024))} KB"


def hist(type_: str, label: str, actor: Optional[dict], at: Optional[datetime] = None, **extra) -> dict:
    return {"type": type_, "label": label, "by": actor, "at": at or utcnow(), **extra}


# ---------------- Scoping ----------------
async def customer_filter(ctx: Ctx) -> dict:
    base = {"company_id": ctx.company_id, "deleted": {"$ne": True}}
    if ctx.role in (SA, ADMIN):
        return base
    if ctx.role == FE:
        return {**base, "assigned_employee_id": ctx.user_id}
    ids = await visible_user_ids(ctx)
    ors: list[dict] = [{"assigned_employee_id": {"$in": ids}}, {"assigned_supervisor_id": {"$in": ids}}]
    if ctx.role == RM and ctx.user.region_ids:
        ors.append({"region_id": {"$in": ctx.user.region_ids}})
    return {**base, "$or": ors}


async def ensure_customer(ctx: Ctx, cid: str) -> dict:
    doc = await db.customers.find_one({"_id": to_oid(cid), "company_id": ctx.company_id, "deleted": {"$ne": True}})
    if not doc:
        raise HTTPException(status_code=404, detail="Customer not found")
    if not await db.customers.count_documents({**await customer_filter(ctx), "_id": doc["_id"]}, limit=1):
        raise HTTPException(status_code=403, detail="This customer is outside your scope")
    return doc


async def meeting_filter(ctx: Ctx) -> dict:
    base = {"company_id": ctx.company_id}
    if ctx.role in (SA, ADMIN):
        return base
    if ctx.role == FE:
        return {**base, "employee_id": ctx.user_id}
    ids = list({*await visible_user_ids(ctx), ctx.user_id})
    # unassigned (e.g. declined urgent) meetings stay visible to the manager who dispatched them
    return {**base, "$or": [{"employee_id": {"$in": ids}}, {"employee_id": None, "dispatch_owner_id": {"$in": ids}}]}


async def ensure_meeting(ctx: Ctx, mid: str) -> dict:
    doc = await db.meetings.find_one({"_id": to_oid(mid), "company_id": ctx.company_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if not await db.meetings.count_documents({**await meeting_filter(ctx), "_id": doc["_id"]}, limit=1):
        raise HTTPException(status_code=403, detail="This meeting is outside your team")
    return doc


# ---------------- Serializers ----------------
def site_out(s: dict) -> dict:
    return {"id": s["id"], "name": s.get("name") or "Main site", "address": s.get("address") or "",
            "lat": s.get("lat"), "lng": s.get("lng"), "radius_m": s.get("radius_m"),
            "has_location": s.get("lat") is not None and s.get("lng") is not None}


def contact_out(c: dict) -> dict:
    return {k: c.get(k) or "" for k in ("id", "name", "designation", "phone", "email")}


def customer_summary(c: dict, names: dict[str, str], regions: dict[str, str]) -> dict:
    sites = c.get("sites", [])
    return {
        "id": str(c["_id"]), "name": c["name"], "category": c.get("category"), "status": c.get("status"),
        "status_label": STATUSES.get(c.get("status"), c.get("status")), "tags": c.get("tags", []),
        "assigned_employee": {"id": c.get("assigned_employee_id"), "name": names.get(c.get("assigned_employee_id"), "Unassigned")},
        "assigned_supervisor": {"id": c.get("assigned_supervisor_id"), "name": names.get(c.get("assigned_supervisor_id"), "Unassigned")},
        "region": {"id": c.get("region_id"), "name": regions.get(c.get("region_id"), "")} if c.get("region_id") else None,
        "site_count": len(sites), "address": sites[0].get("address", "") if sites else "",
        "missing_location": any(s.get("lat") is None for s in sites), "is_demo": c.get("is_demo", False),
    }


async def user_names(ids) -> dict[str, str]:
    oids = [to_oid(i) for i in {i for i in ids if i}]
    return {str(u["_id"]): u["name"] async for u in db.users.find({"_id": {"$in": oids}}, {"name": 1})}


async def region_names(company_id: str) -> dict[str, str]:
    return {str(r["_id"]): r["name"] async for r in db.regions.find({"company_id": company_id})}


def _fix(f: Optional[dict], tz: str) -> Optional[dict]:
    if not f:
        return None
    out = {k: v for k, v in f.items() if k not in ("at", "client_id")}
    out.update({"at": iso(f["at"]), "time": geo.hhmm(tz, f["at"])})
    if "time_on_site_min" in f:
        out["time_on_site_label"] = tr.hours_label(f["time_on_site_min"])
    return out


def meeting_out(m: dict, tz: str) -> dict:
    rep = m.get("report")
    report = None
    if rep:
        report = {k: rep.get(k) for k in ("notes", "work_completed", "requirements", "outcome", "submitted_by",
                                           "synced_later", "edited_by", "transcript")}
        report.update({"outcome_label": OUTCOMES.get(rep.get("outcome"), rep.get("outcome")),
                       "submitted_at": iso(rep.get("submitted_at")), "edited_at": iso(rep.get("edited_at")),
                       "submitted_time": geo.hhmm(tz, rep["submitted_at"]) if rep.get("submitted_at") else None,
                       "custom": rep.get("custom")})
    dep = m.get("departure")
    return {
        "id": str(m["_id"]), "customer": {"id": m["customer_id"], "name": m["customer_name"]},
        "site": {"id": m["site_id"], "name": m.get("site_name"), "address": m.get("address"), "lat": m.get("lat"),
                 "lng": m.get("lng"), "radius_m": m.get("radius_m")},
        "contact": m.get("contact"), "purpose": m.get("purpose", ""), "priority": m["priority"],
        "priority_label": PRIORITIES.get(m["priority"]), "status": m["status"],
        "status_label": MEETING_STATUSES.get(m["status"]), "date": m["date"], "start_time": m["start_time"],
        "end_time": geo.hhmm(tz, m["end_at"]), "duration_min": m["duration_min"], "timing": m["timing"],
        "start_at": iso(m["start_at"]), "end_at": iso(m["end_at"]),
        "employee": {"id": m["employee_id"], "name": m["employee_name"]},
        "arrival": _fix(m.get("arrival"), tz), "departure": _fix(dep, tz), "report": report,
        "cancel": {"reason": m["cancel"]["reason"], "by": m["cancel"].get("by"), "at": iso(m["cancel"]["at"])} if m.get("cancel") else None,
        "time_on_site_label": tr.hours_label(dep["time_on_site_min"]) if dep else None,
        "is_demo": m.get("is_demo", False), "task_type_id": m.get("task_type_id"), "leave_flag": m.get("leave_flag"),
        "carried_from_label": m.get("carried_from_label"), "repeat_label": m.get("repeat_label"),
        "sequence": m.get("sequence"), "eta_at": iso(m.get("eta_at")),
        "recurrence_id": m.get("recurrence_id"), "carried_from_id": m.get("carried_from_id"),
        "unassigned": m["employee_id"] is None,
        "urgent": {"status": m["urgent"]["status"], "reason": m["urgent"].get("reason"),
                   "assigned_by": m["urgent"].get("assigned_by")} if m.get("urgent") else None,
    }


def history_out(m: dict, tz: str) -> list[dict]:
    return [{"type": h["type"], "label": h["label"], "by": h.get("by"), "reason": h.get("reason"),
             "at": iso(h["at"]), "date": geo.local_date(tz, h["at"]), "time": geo.hhmm(tz, h["at"])}
            for h in reversed(m.get("history", []))]


def file_out(f: dict, tz: str) -> dict:
    return {"id": str(f["_id"]), "name": f["name"], "kind": f["kind"], "content_type": f["content_type"],
            "size": f["size"], "size_label": size_label(f["size"]), "uploader": f["uploader"],
            "date": geo.local_date(tz, f["created_at"]), "time": geo.hhmm(tz, f["created_at"]),
            "duration_s": f.get("duration_s"), "synced_later": f.get("synced_later", False),
            "url": storage.signed_url(str(f["_id"]))}


async def files_for(owner_type: str, owner_id: str, tz: str, kind: Optional[str] = None) -> list[dict]:
    flt = {"owner_type": owner_type, "owner_id": owner_id, "is_deleted": False}
    if kind:
        flt["kind"] = kind
    return [file_out(f, tz) async for f in db.files.find(flt).sort("created_at", 1)]


def follow_up_out(f: dict, tz: str, now: datetime) -> dict:
    active = f["status"] in ("open", "in_progress")
    return {"id": str(f["_id"]), "customer": {"id": f["customer_id"], "name": f["customer_name"]},
            "meeting_id": f.get("meeting_id"), "date": f["date"], "time": f["time"], "due_at": iso(f["due_at"]),
            "remarks": f.get("remarks", ""), "responsible": {"id": f["responsible_id"], "name": f["responsible_name"]},
            "status": f["status"], "status_label": FOLLOW_UP_STATUSES[f["status"]],
            "overdue": active and f["due_at"] < now, "is_demo": f.get("is_demo", False),
            "repeat": f.get("repeat"), "repeat_label": ({"weekly": "Weekly", "monthly": "Monthly"}.get((f.get("repeat") or {}).get("freq"), "")
                                                         + (f" until {f['repeat']['until']}" if (f.get("repeat") or {}).get("until") else "")) or None}


# ---------------- Missed visits ----------------
async def mark_missed(company: Company, now: Optional[datetime] = None) -> None:
    now = now or utcnow()
    grace = tr.settings_for(company)["missed_visit_grace_min"]
    cursor = db.meetings.find({"company_id": company.id, "status": "planned",
                               "end_at": {"$lte": now - timedelta(minutes=grace)}})
    async for m in cursor:
        res = await db.meetings.update_one(
            {"_id": m["_id"], "status": "planned"},
            {"$set": {"status": "missed", "missed_at": now, "updated_at": now},
             "$push": {"history": hist("missed", "Marked Missed: no arrival", None, now)}})
        if res.modified_count:
            await db.exceptions.insert_one({
                "company_id": company.id, "user_id": m["employee_id"], "user_name": m["employee_name"],
                "type": "missed_visit", "label": f"Missed visit: {m['customer_name']} at {m['start_time']}",
                "severity": "medium", "status": "open", "date": m["date"], "started_at": m["start_at"],
                "lat": m.get("lat"), "lng": m.get("lng"), "meeting_id": str(m["_id"]), "created_at": now, "updated_at": now,
            })


async def mark_missed_all() -> None:
    async for doc in db.companies.find({}):
        await mark_missed(Company.from_mongo(doc))
