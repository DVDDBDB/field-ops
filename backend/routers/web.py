"""Phase 6 web dashboard APIs: overview KPIs, employee 360, visits board, move/bulk assign, follow-up calendar, attendance.
Everything is scope-filtered with the Phase 1 visibility service (webscope.people / crm.meeting_filter)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, to_oid
from core.models import FE, User, utcnow
from routers import dispatch as dispatch_router
from routers import plans
from routers.visits import local_dt
from services import audit, crm, geo, reporting, webscope
from services import tracking as tr
from services.people import bad, serialize_user
from services.visibility import ensure_visible

router = APIRouter(prefix="/web", tags=["web"])
WEB_BLOCKED = "The web dashboard is for managers. Please use the FieldPilot mobile app."
TABS = ["planned", "in_progress", "report_pending", "completed", "missed", "urgent", "cancelled"]


def managers_only(ctx: Ctx) -> None:
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail=WEB_BLOCKED)


def filters(employee_id: Optional[str] = None, supervisor_id: Optional[str] = None, branch_id: Optional[str] = None,
            department_id: Optional[str] = None, region_id: Optional[str] = None) -> dict:
    return {"employee_id": employee_id, "supervisor_id": supervisor_id, "branch_id": branch_id,
            "department_id": department_id, "region_id": region_id}


@router.get("/access")
async def web_access(ctx: Ctx = Depends(get_ctx)):
    """REQ-237: the web client calls this right after login and signs field employees out with `message`."""
    allowed = ctx.role != FE
    return {"allowed": allowed, "role": ctx.role, "message": None if allowed else WEB_BLOCKED}


@router.get("/overview")
async def overview(range: str = "today", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                   f: dict = Depends(filters), ctx: Ctx = Depends(get_ctx)):
    """REQ-242 KPIs for Today / Week / Month / Custom."""
    managers_only(ctx)
    tz = ctx.company.timezone
    d0, d1 = webscope.date_range(tz, range, from_, to)
    users = await webscope.people(ctx, **f)
    ids = [str(u["_id"]) for u in users]
    active = [u for u in users if u.get("status") == "active"]
    today = geo.local_date(tz, utcnow())
    att = await db.attendance.distinct("user_id", {"company_id": ctx.company_id, "user_id": {"$in": [str(u["_id"]) for u in active]}, "date": {"$gte": d0, "$lte": d1},
                                                   "is_sample": {"$ne": True}})
    ms = await reporting.meetings_in(ctx, d0, d1, f)
    by = {s: sum(1 for m in ms if m["status"] == s) for s in ("planned", "in_progress", "report_pending", "completed", "missed", "cancelled")}
    now = utcnow()
    overdue = await db.follow_ups.count_documents({"company_id": ctx.company_id, "responsible_id": {"$in": ids + ([] if webscope.narrowed(**f) else [ctx.user_id])},
                                                   "status": {"$in": ["open", "in_progress"]}, "due_at": {"$lt": now}})
    exc = await db.exceptions.find({"company_id": ctx.company_id, "user_id": {"$in": ids}, "status": "open"}).sort("updated_at", -1).to_list(5)
    awaiting = await db.plans.find({"company_id": ctx.company_id, "employee_id": {"$in": ids}, "status": "submitted", "date": {"$gte": today}}).sort("date", 1).to_list(10)
    names = {str(u["_id"]): u["name"] for u in users}
    return {
        "range": {"key": range, "from": d0, "to": d1},
        "kpis": {"employees": len(active), "checked_in": len(att), "not_checked_in": max(0, len(active) - len(att)),
                 "planned": by["planned"], "in_progress": by["in_progress"], "completed": by["completed"], "missed": by["missed"],
                 "report_pending": by["report_pending"], "cancelled": by["cancelled"],
                 "urgent": sum(1 for m in ms if m["priority"] == "urgent" and m["status"] != "cancelled"),
                 "overdue_follow_ups": overdue, "km_travelled": await reporting.km_total(ctx, ids, d0, d1)},
        "latest_exceptions": [{"id": str(e["_id"]), "type": e["type"], "label": e.get("label"), "employee": names.get(e["user_id"]),
                               "employee_id": e["user_id"], "date": e.get("date")} for e in exc],
        "plans_awaiting_approval": [{"id": str(p["_id"]), "employee": {"id": p["employee_id"], "name": names.get(p["employee_id"])}, "date": p["date"]} for p in awaiting],
    }


@router.get("/employees/{uid}/360")
async def employee_360(uid: str, ctx: Ctx = Depends(get_ctx)):
    """REQ-255: profile, live status, today's plan, recent visits, open follow-ups, 30-day attendance."""
    managers_only(ctx)
    emp: User = await ensure_visible(ctx, uid)
    tz = ctx.company.timezone
    company = ctx.company
    s = tr.settings_for(company)
    udoc = await db.users.find_one({"_id": to_oid(uid)})
    today = geo.local_date(tz, utcnow())
    plan_view = None
    if emp.role == FE:
        plan_view = await plans.render(ctx, emp, await plans.get_plan(company, emp, today))
    recent = await db.meetings.find({"company_id": ctx.company_id, "employee_id": uid, "date": {"$lte": today}}).sort("start_at", -1).to_list(10)
    fus = await db.follow_ups.find({"company_id": ctx.company_id, "responsible_id": uid, "status": {"$in": ["open", "in_progress"]}}).sort("due_at", 1).to_list(20)
    from datetime import date as date_cls, timedelta
    start = (date_cls.fromisoformat(today) - timedelta(days=29)).isoformat()
    att = await reporting.attendance(ctx, start, today, {"employee_id": uid})
    route_days = sorted(await db.location_points.distinct("date", {"user_id": uid, "date": {"$gte": start}, "is_sample": {"$ne": True}}), reverse=True)
    return {"profile": await serialize_user(ctx.company_id, emp), "live": await tr.marker_for(company, udoc, s),
            "today_plan": plan_view, "recent_visits": [crm.meeting_out(m, tz) for m in recent],
            "open_follow_ups": [crm.follow_up_out(x, tz, utcnow()) for x in fus],
            "attendance_30_days": att, "route_history_dates": route_days}


@router.get("/visits")
async def visits_board(tab: str = "planned", range: str = "today", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                       customer_id: Optional[str] = None, priority: Optional[str] = None, limit: int = 500,
                       f: dict = Depends(filters), ctx: Ctx = Depends(get_ctx)):
    managers_only(ctx)
    if tab not in TABS:
        raise bad(f"Tab must be one of {', '.join(TABS)}")
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    extra = {}
    if customer_id:
        extra["customer_id"] = customer_id
    if priority:
        extra["priority"] = priority
    ms = await reporting.meetings_in(ctx, d0, d1, f, extra)
    counts = {t: (sum(1 for m in ms if m["priority"] == "urgent" and m["status"] != "cancelled") if t == "urgent" else sum(1 for m in ms if m["status"] == t)) for t in TABS}
    sel = [m for m in ms if (m["priority"] == "urgent" and m["status"] != "cancelled") if tab == "urgent"] if tab == "urgent" else [m for m in ms if m["status"] == tab]
    return {"range": {"from": d0, "to": d1}, "tab": tab, "counts": counts, "items": [crm.meeting_out(m, ctx.company.timezone) for m in sel[:min(limit, 2000)]]}


class MoveIn(BaseModel):
    date: Optional[str] = None
    start_time: Optional[str] = None
    employee_id: Optional[str] = None
    confirm_fixed: bool = False
    assign_anyway: bool = False


FIXED_CONFIRM = "This is a Fixed appointment. Send confirm_fixed to move it."


@router.post("/visits/{mid}/move")
async def move_visit(mid: str, body: MoveIn, ctx: Ctx = Depends(get_ctx)):
    """Calendar drag: reschedule and/or reassign (Phase 5 conflict check on reassignment)."""
    managers_only(ctx)
    m = await crm.ensure_meeting(ctx, mid)
    if m["status"] != "planned":
        raise bad("Only planned visits can be moved")
    new_date, new_time = body.date or m["date"], body.start_time or m["start_time"]
    resched = (new_date, new_time) != (m["date"], m["start_time"])
    reassign = bool(body.employee_id) and body.employee_id != m.get("employee_id")
    if not resched and not reassign:
        raise bad("Nothing to change")
    if m["timing"] == "fixed" and not body.confirm_fixed:
        raise HTTPException(status_code=409, detail=FIXED_CONFIRM)
    if resched:
        start = local_dt(ctx.company.timezone, new_date, new_time)
        if start < utcnow():
            raise bad("Choose a time in the future")
    if reassign:
        await dispatch_router.assign(mid, dispatch_router.AssignIn(employee_id=body.employee_id, assign_anyway=body.assign_anyway), ctx)
    if resched:
        from datetime import timedelta
        now = utcnow()
        await db.meetings.update_one({"_id": m["_id"]}, {
            "$set": {"date": new_date, "start_time": new_time, "start_at": start, "end_at": start + timedelta(minutes=m["duration_min"]), "updated_at": now},
            "$push": {"history": crm.hist("rescheduled", f"Moved to {new_date} {new_time} by {ctx.user.name}", ctx.actor(), now)}})
        await audit.record(ctx.company_id, audit.MEETING_UPDATED, actor=ctx.actor(), target={"type": "meeting", "id": mid, "name": m["customer_name"]},
                           before={"date": m["date"], "start_time": m["start_time"]}, after={"date": new_date, "start_time": new_time})
    return crm.meeting_out(await db.meetings.find_one({"_id": m["_id"]}), ctx.company.timezone)


class BulkIn(BaseModel):
    meeting_ids: list[str]
    employee_id: str


@router.post("/visits/bulk-assign")
async def bulk_assign(body: BulkIn, ctx: Ctx = Depends(get_ctx)):
    """REQ-259: never silently overrides conflicts."""
    managers_only(ctx)
    if not body.meeting_ids:
        raise bad("Select at least one visit")
    if len(body.meeting_ids) > 200:
        raise bad("Select up to 200 visits at a time")
    done, skipped = [], []
    from services import notify
    async with notify.grouped_new_visits(ctx.company_id, ctx.company.timezone):
        for mid in dict.fromkeys(body.meeting_ids):
            try:
                await dispatch_router.assign(mid, dispatch_router.AssignIn(employee_id=body.employee_id), ctx)
                done.append(mid)
            except HTTPException as exc:
                skipped.append({"meeting_id": mid, "reason": exc.detail if isinstance(exc.detail, str) else "Could not assign"})
    return {"assigned": done, "skipped": skipped, "message": f"{len(done)} assigned, {len(skipped)} skipped"}


class FuMoveIn(BaseModel):
    date: str
    time: Optional[str] = None


@router.post("/follow-ups/{fid}/reschedule")
async def reschedule_follow_up(fid: str, body: FuMoveIn, ctx: Ctx = Depends(get_ctx)):
    managers_only(ctx)
    f = await db.follow_ups.find_one({"_id": to_oid(fid), "company_id": ctx.company_id})
    if not f:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    if f["responsible_id"] != ctx.user_id:
        await ensure_visible(ctx, f["responsible_id"])
    if f["status"] in ("done", "cancelled"):
        raise bad("Only open follow-ups can be rescheduled")
    tz = ctx.company.timezone
    if body.date < geo.local_date(tz, utcnow()):
        raise bad("Follow-up date must be in the future")
    t = body.time or f["time"]
    due = local_dt(tz, body.date, t)
    if due <= utcnow():
        raise bad("Follow-up date must be in the future")
    await db.follow_ups.update_one({"_id": f["_id"]}, {"$set": {"date": body.date, "time": t, "due_at": due, "updated_at": utcnow()}})
    await audit.record(ctx.company_id, audit.MEETING_UPDATED, actor=ctx.actor(), target={"type": "follow_up", "id": fid, "name": f["customer_name"]},
                       before={"date": f["date"], "time": f["time"]}, after={"date": body.date, "time": t})
    return crm.follow_up_out(await db.follow_ups.find_one({"_id": f["_id"]}), tz, utcnow())


@router.get("/follow-ups")
async def follow_up_calendar(range: str = "month", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                             f: dict = Depends(filters), ctx: Ctx = Depends(get_ctx)):
    managers_only(ctx)
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    users = await webscope.people(ctx, **{**f, "roles": None})
    ids = [str(u["_id"]) for u in users] + ([ctx.user_id] if not webscope.narrowed(**f) else [])
    docs = await db.follow_ups.find({"company_id": ctx.company_id, "responsible_id": {"$in": ids}, "date": {"$gte": d0, "$lte": d1}}).sort("due_at", 1).to_list(5000)
    return {"range": {"from": d0, "to": d1}, "items": [crm.follow_up_out(x, ctx.company.timezone, utcnow()) for x in docs]}


@router.get("/attendance")
async def attendance(range: str = "today", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                     f: dict = Depends(filters), ctx: Ctx = Depends(get_ctx)):
    managers_only(ctx)
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    return {"range": {"from": d0, "to": d1}, **await reporting.attendance(ctx, d0, d1, f)}
