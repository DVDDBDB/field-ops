"""Meetings (visits): scheduling, GPS-verified arrival/departure, mandatory report, follow-ups, history."""
import calendar
from datetime import date as date_cls, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, to_oid
from core.models import FE, utcnow
from services import audit, crm, geo, recurrence
from services import tracking as tr
from services.people import bad
from services.visibility import ensure_visible, visible_user_ids

router = APIRouter(tags=["visits"])
SKEW = timedelta(minutes=2)


def local_dt(tz: str, date: str, hhmm: str) -> datetime:
    try:
        start, _ = geo.day_bounds(tz, date)
        t = geo.parse_hhmm(hhmm)
    except Exception:
        raise bad("Use YYYY-MM-DD for the date and HH:MM for the time")
    return start + timedelta(hours=t.hour, minutes=t.minute)


def action_time(at: Optional[datetime]) -> datetime:
    now = utcnow()
    if not at:
        return now
    if at.tzinfo is None:
        from datetime import timezone
        at = at.replace(tzinfo=timezone.utc)
    return min(at, now)


async def detail(ctx: Ctx, m: dict) -> dict:
    from routers.assist import out as assist_out
    tz = ctx.company.timezone
    now = utcnow()
    mid = str(m["_id"])
    is_mine = m["employee_id"] == ctx.user_id
    fus = await db.follow_ups.find({"company_id": ctx.company_id, "meeting_id": mid}).sort("due_at", 1).to_list(20)
    customer = await db.customers.find_one({"_id": to_oid(m["customer_id"])}, {"contacts": 1, "status": 1, "category": 1})
    st = m["status"]
    return {
        **crm.meeting_out(m, tz),
        "history": crm.history_out(m, tz),
        "files": await crm.files_for("meeting", mid, tz),
        "follow_ups": [crm.follow_up_out(f, tz, now) for f in fus],
        "customer_contacts": [crm.contact_out(c) for c in (customer or {}).get("contacts", [])],
        "can": {
            "arrive": is_mine and st == "planned",
            "depart": is_mine and st == "in_progress",
            "report": is_mine and st in ("in_progress", "report_pending") and not m.get("report"),
            "edit_report": ctx.role != FE and bool(m.get("report")),
            "cancel": st == "planned" and (is_mine or ctx.role != FE),
            "edit": st == "planned" and (is_mine or ctx.role != FE),
            "assign": st == "planned" and ctx.role != FE,
            "respond": is_mine and (m.get("urgent") or {}).get("status") == "pending",
        },
        "ai_fill": assist_out(m.get("ai_fill")) if is_mine or ctx.role != FE else None,
        "recurring": bool(m.get("recurrence_id")),
    }


# ---------------- Scheduling ----------------
class MeetingIn(BaseModel):
    unassigned: bool = False  # urgent visits a manager will assign / dispatch next
    customer_id: str
    site_id: str
    contact_id: Optional[str] = None
    purpose: str = ""
    priority: str = "medium"
    date: str
    start_time: str
    duration_min: int = 30
    timing: str = "flexible"
    employee_id: Optional[str] = None
    confirm_overlap: bool = False
    repeat: Optional["RepeatIn"] = None
    task_type_id: Optional[str] = None  # Phase 8; default "Visit"


class RepeatIn(BaseModel):
    freq: str  # daily | weekly | monthly
    weekdays: list[int] = []  # 0 = Monday
    until: Optional[str] = None
    count: Optional[int] = None


MeetingIn.model_rebuild()


@router.get("/meetings")
async def list_meetings(employee: Optional[str] = None, date_from: Optional[str] = Query(None, alias="from"),
                        date_to: Optional[str] = Query(None, alias="to"), status: Optional[str] = None,
                        ctx: Ctx = Depends(get_ctx)):
    await crm.mark_missed(ctx.company)
    tz = ctx.company.timezone
    today = geo.local_date(tz, utcnow())
    flt = await crm.meeting_filter(ctx)
    if employee:
        await ensure_visible(ctx, employee)
        flt["employee_id"] = employee
    flt["date"] = {"$gte": date_from or today, "$lte": date_to or date_from or today}
    if status:
        flt["status"] = {"$in": status.split(",")}
    docs = await db.meetings.find(flt).sort([("start_at", 1), ("_id", 1)]).to_list(2000)
    return {"today": today, "timezone": tz, "items": [crm.meeting_out(m, tz) for m in docs]}


@router.post("/meetings", status_code=201)
async def create_meeting(body: MeetingIn, ctx: Ctx = Depends(get_ctx)):
    tz = ctx.company.timezone
    if body.unassigned and (ctx.role == FE or body.priority != "urgent"):
        raise bad("Only managers can leave an urgent visit unassigned")
    emp_id = None if body.unassigned else (body.employee_id or ctx.user_id)
    if ctx.role == FE and emp_id != ctx.user_id:
        raise HTTPException(status_code=403, detail="You can only schedule meetings for yourself")
    emp = await ensure_visible(ctx, emp_id) if emp_id else None
    if emp and emp.status != "active":
        raise bad("This person is inactive")
    c = await crm.ensure_customer(ctx, body.customer_id)
    site = next((s for s in c.get("sites", []) if s["id"] == body.site_id), None)
    if not site:
        raise bad("Choose a site")
    if site.get("lat") is None:
        raise bad("Add a map location for this site")
    contact = next((x for x in c.get("contacts", []) if x["id"] == body.contact_id), None) if body.contact_id else None
    if body.priority not in crm.PRIORITIES:
        raise bad("Choose a priority")
    if body.timing not in ("fixed", "flexible"):
        raise bad("Choose Fixed or Flexible")
    if not 5 <= body.duration_min <= 720:
        raise bad("Duration must be between 5 and 720 minutes")
    start = local_dt(tz, body.date, body.start_time)
    end = start + timedelta(minutes=body.duration_min)
    if emp_id and not body.confirm_overlap:
        clash = await db.meetings.find_one({"company_id": ctx.company_id, "employee_id": emp_id, "timing": "fixed",
                                            "status": {"$in": ["planned", "in_progress"]},
                                            "start_at": {"$lt": end}, "end_at": {"$gt": start}}, sort=[("start_at", 1)])
        if clash:
            raise HTTPException(status_code=409, detail=f"Overlaps with {clash['customer_name']} at {clash['start_time']}")
    now = utcnow()
    doc = {
        "company_id": ctx.company_id, "customer_id": str(c["_id"]), "customer_name": c["name"],
        "site_id": site["id"], "site_name": site.get("name"), "address": site.get("address"),
        "lat": site["lat"], "lng": site["lng"], "radius_m": site.get("radius_m") or tr.settings_for(ctx.company)["geofence_radius_m"],
        "contact": crm.contact_out(contact) if contact else None, "purpose": body.purpose.strip(),
        "priority": body.priority, "status": "planned", "date": body.date, "start_time": geo.hhmm(tz, start),
        "start_at": start, "end_at": end, "duration_min": body.duration_min, "timing": body.timing,
        "employee_id": emp_id, "employee_name": emp.name if emp else None,
        "dispatch_owner_id": ctx.user_id if ctx.role != FE else None, "urgent": None,
        # Phase 4 (route planning / recurrence / carry-forward) fields
        "sequence": None, "eta_at": None, "recurrence_id": None, "carried_from_id": None,
        "history": [crm.hist("created", f"Scheduled by {ctx.user.name}", ctx.actor(), now)],
        "is_demo": False, "created_by": ctx.user_id, "created_at": now, "updated_at": now,
    }
    from routers.hr import ensure_task_types
    doc["task_type_id"] = body.task_type_id or await ensure_task_types(ctx.company_id)
    if body.repeat:
        r = body.repeat
        if r.freq not in recurrence.FREQ_LABEL:
            raise bad("Choose Daily, Weekly or Monthly")
        if r.freq == "weekly" and (not r.weekdays or any(d < 0 or d > 6 for d in r.weekdays)):
            raise bad("Choose the weekdays")
        if r.until and r.until < body.date:
            raise bad("The end date must be after the first meeting")
        template = {k: v for k, v in doc.items() if k not in ("_id", "date", "start_at", "end_at", "history", "status", "created_at", "updated_at")}
        series = {"company_id": ctx.company_id, "freq": r.freq, "weekdays": sorted(set(r.weekdays)), "until": r.until, "count": r.count,
                  "start_date": body.date, "template": template, "active": True, "generated_until": None, "generated_count": 0,
                  "created_by": ctx.actor(), "created_at": now}
        sres = await db.meeting_series.insert_one(series)
        series["_id"] = sres.inserted_id
        await recurrence.generate(series, tz)
        first = await db.meetings.find_one({"recurrence_id": str(sres.inserted_id)}, sort=[("start_at", 1)])
        if not first:
            raise bad("No occurrences match these repeat settings")
        if emp_id and emp_id != ctx.user_id:
            from services import notify
            await notify.new_visit(ctx.company_id, emp_id, first, tz, body=f"Repeats {recurrence.label(series)}")
        return await detail(ctx, first)
    res = await db.meetings.insert_one(doc)
    doc["_id"] = res.inserted_id
    if emp_id and emp_id != ctx.user_id:  # created for someone else → tell them (Meetings category)
        from services import notify
        await notify.new_visit(ctx.company_id, emp_id, doc, tz)
    return await detail(ctx, doc)


class MeetingEdit(BaseModel):
    start_time: Optional[str] = None
    duration_min: Optional[int] = None
    priority: Optional[str] = None
    timing: Optional[str] = None
    purpose: Optional[str] = None
    scope: str = "this"  # this | future (recurring meetings)


@router.patch("/meetings/{mid}")
async def edit_meeting(mid: str, body: MeetingEdit, ctx: Ctx = Depends(get_ctx)):
    m = await crm.ensure_meeting(ctx, mid)
    if ctx.role == FE and m["employee_id"] != ctx.user_id:
        raise HTTPException(status_code=403, detail="Only the assigned employee can do this")
    if m["status"] != "planned":
        raise bad("Only planned meetings can be edited")
    upd = body.model_dump(exclude_none=True, exclude={"scope"})
    if "priority" in upd and upd["priority"] not in crm.PRIORITIES:
        raise bad("Choose a priority")
    if "timing" in upd and upd["timing"] not in ("fixed", "flexible"):
        raise bad("Choose Fixed or Flexible")
    if "start_time" in upd:
        upd["start_time"] = geo.hhmm(ctx.company.timezone, local_dt(ctx.company.timezone, m["date"], upd["start_time"]))
    if "duration_min" in upd and not 5 <= upd["duration_min"] <= 720:
        raise bad("Duration must be between 5 and 720 minutes")
    targets = [m]
    if body.scope == "future" and m.get("recurrence_id"):
        targets = await db.meetings.find({"recurrence_id": m["recurrence_id"], "date": {"$gte": m["date"]}, "status": "planned"}).to_list(500)
        await db.meeting_series.update_one({"_id": to_oid(m["recurrence_id"])}, {"$set": {f"template.{k}": v for k, v in upd.items()}})
    now = utcnow()
    for t in targets:
        st = local_dt(ctx.company.timezone, t["date"], upd.get("start_time", t["start_time"]))
        dur = upd.get("duration_min", t["duration_min"])
        await db.meetings.update_one({"_id": t["_id"]}, {
            "$set": {**upd, "start_at": st, "end_at": st + timedelta(minutes=dur), "updated_at": now},
            "$push": {"history": crm.hist("edited", f"Edited by {ctx.user.name}" + (" (this and future meetings)" if body.scope == "future" else ""), ctx.actor(), now)}})
    await audit.record(ctx.company_id, audit.MEETING_UPDATED, actor=ctx.actor(), target={"type": "meeting", "id": mid, "name": m["customer_name"]},
                       after={**upd, "scope": body.scope, "count": len(targets)})
    if m.get("employee_id") and m["employee_id"] != ctx.user_id and ({"start_time", "duration_min"} & upd.keys()):
        from services import notify
        await notify.send(ctx.company_id, m["employee_id"], "meeting_rescheduled", f"Meeting rescheduled: {m['customer_name']}",
                          f"{m['date']} {upd.get('start_time', m['start_time'])} · by {ctx.user.name}", link={"type": "meeting", "id": mid},
                          tz=ctx.company.timezone)
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


@router.post("/meetings/{mid}/end-series")
async def end_series(mid: str, ctx: Ctx = Depends(get_ctx)):
    """Stop a recurring series after this meeting: later planned occurrences are cancelled."""
    m = await crm.ensure_meeting(ctx, mid)
    if not m.get("recurrence_id"):
        raise bad("This meeting does not repeat")
    if ctx.role == FE and m["employee_id"] != ctx.user_id:
        raise HTTPException(status_code=403, detail="Only the assigned employee can do this")
    now = utcnow()
    await db.meeting_series.update_one({"_id": to_oid(m["recurrence_id"])}, {"$set": {"active": False, "until": m["date"]}})
    res = await db.meetings.update_many(
        {"recurrence_id": m["recurrence_id"], "date": {"$gt": m["date"]}, "status": "planned"},
        {"$set": {"status": "cancelled", "cancel": {"reason": "Series ended", "by": ctx.actor(), "at": now}, "updated_at": now},
         "$push": {"history": crm.hist("cancelled", f"Series ended by {ctx.user.name}", ctx.actor(), now)}})
    await audit.record(ctx.company_id, audit.MEETING_UPDATED, actor=ctx.actor(), target={"type": "meeting", "id": mid, "name": m["customer_name"]},
                       after={"series_ended": True, "cancelled": res.modified_count})
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


@router.get("/meetings/{mid}")
async def get_meeting(mid: str, ctx: Ctx = Depends(get_ctx)):
    await crm.mark_missed(ctx.company)
    return await detail(ctx, await crm.ensure_meeting(ctx, mid))


class CancelIn(BaseModel):
    reason: str


@router.post("/meetings/{mid}/cancel")
async def cancel_meeting(mid: str, body: CancelIn, ctx: Ctx = Depends(get_ctx)):
    m = await crm.ensure_meeting(ctx, mid)
    if ctx.role == FE and m["employee_id"] != ctx.user_id:
        raise HTTPException(status_code=403, detail="Only the assigned employee can do this")
    if m["status"] != "planned":
        raise bad("Only planned meetings can be cancelled")
    reason = body.reason.strip()
    if not reason:
        raise bad("Add a reason to cancel")
    now = utcnow()
    await db.meetings.update_one({"_id": m["_id"]}, {
        "$set": {"status": "cancelled", "cancel": {"reason": reason, "by": ctx.actor(), "at": now}, "updated_at": now},
        "$push": {"history": crm.hist("cancelled", f"Cancelled by {ctx.user.name}", ctx.actor(), now, reason=reason)}})
    await audit.record(ctx.company_id, audit.MEETING_CANCELLED, actor=ctx.actor(),
                       target={"type": "meeting", "id": mid, "name": m["customer_name"]}, meta={"reason": reason})
    from services import notify
    await notify.resolve_actions(ctx.company_id, mid)  # no Accept on a cancelled urgent visit
    if m.get("employee_id") and m["employee_id"] != ctx.user_id:
        await notify.send(ctx.company_id, m["employee_id"], "meeting_cancelled", f"Meeting cancelled: {m['customer_name']}",
                          f"{m['date']} {m['start_time']} · by {ctx.user.name}", link={"type": "meeting", "id": mid}, tz=ctx.company.timezone)
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


# ---------------- Arrival / departure ----------------
class ActionIn(BaseModel):
    lat: Optional[float] = None
    lng: Optional[float] = None
    accuracy: Optional[float] = None
    at: Optional[datetime] = None
    reason: Optional[str] = None
    client_id: Optional[str] = None
    queued: bool = False
    is_mock: bool = False


def own(ctx: Ctx, m: dict) -> None:
    if m["employee_id"] != ctx.user_id:
        raise HTTPException(status_code=403, detail="Only the assigned employee can do this")


@router.post("/meetings/{mid}/arrive")
async def arrive(mid: str, body: ActionIn, ctx: Ctx = Depends(get_ctx)):
    m = await crm.ensure_meeting(ctx, mid)
    own(ctx, m)
    if body.client_id and (m.get("arrival") or {}).get("client_id") == body.client_id:
        return await detail(ctx, m)  # idempotent replay
    at = action_time(body.at)
    tz = ctx.company.timezone
    late_sync = m["status"] == "missed" and m.get("missed_at") and at < m["missed_at"]
    if m["status"] != "planned" and not late_sync:
        raise bad({"cancelled": "This meeting was cancelled", "missed": "This visit was marked Missed"}.get(
            m["status"], "Arrival is already recorded"))
    att = await tr.attendance_for(ctx.user_id, geo.local_date(tz, at))
    if not att or att["check_in"]["at"] > at + SKEW or (att.get("check_out") and att["check_out"]["at"] < at):
        raise bad("Check in for the day first")
    if body.lat is None or body.lng is None:
        raise bad("Location is off. Turn it on to check in.")
    dist = round(geo.haversine_m(m["lat"], m["lng"], body.lat, body.lng))
    radius = m["radius_m"]
    reason = (body.reason or "").strip()
    if dist > radius and not reason:
        raise bad(f"You are {dist} m from the site. Move closer to check in.")
    flag = f"Outside site radius ({dist} m)" if dist > radius else None
    arrival = {"at": at, "lat": body.lat, "lng": body.lng, "accuracy": body.accuracy, "distance_m": dist,
               "within_radius": dist <= radius, "flag": flag, "reason": reason or None, "is_mock": body.is_mock,
               "synced_later": body.queued, "client_id": body.client_id}
    label = f"Arrived {dist} m from site" + (f" · {flag}" if flag else "")
    res = await db.meetings.update_one({"_id": m["_id"], "status": m["status"]}, {
        "$set": {"status": "in_progress", "arrival": arrival, "updated_at": utcnow()},
        "$push": {"history": crm.hist("arrived", label, ctx.actor(), at, reason=reason or None)}})
    if res.modified_count:
        if late_sync:
            await db.exceptions.update_many({"meeting_id": mid, "status": "open"},
                                            {"$set": {"status": "resolved", "resolved_at": utcnow()}})
        await tr.timeline(ctx.company_id, ctx.user_id, geo.local_date(tz, at), at, "visit_arrived",
                          f"Arrived at {m['customer_name']}", meeting_id=mid)
    from services import alerts as _alerts
    fresh = await db.meetings.find_one({"_id": m["_id"]})
    if fresh.get("arrival"):
        await _alerts.on_arrival(ctx.company, fresh, await db.users.find_one({"_id": to_oid(ctx.user_id)}))
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


@router.post("/meetings/{mid}/depart")
async def depart(mid: str, body: ActionIn, ctx: Ctx = Depends(get_ctx)):
    m = await crm.ensure_meeting(ctx, mid)
    own(ctx, m)
    if body.client_id and (m.get("departure") or {}).get("client_id") == body.client_id:
        return await detail(ctx, m)
    if m["status"] != "in_progress" or not m.get("arrival"):
        raise bad("Mark arrival first" if not m.get("arrival") else "Departure is already recorded")
    at = max(action_time(body.at), m["arrival"]["at"])
    mins = int((at - m["arrival"]["at"]).total_seconds() // 60)
    dist = round(geo.haversine_m(m["lat"], m["lng"], body.lat, body.lng)) if body.lat is not None and body.lng is not None else None
    departure = {"at": at, "lat": body.lat, "lng": body.lng, "distance_m": dist, "time_on_site_min": mins,
                 "auto": False, "synced_later": body.queued, "client_id": body.client_id}
    status = "completed" if m.get("report") else "report_pending"
    await db.meetings.update_one({"_id": m["_id"]}, {
        "$set": {"status": status, "departure": departure, "updated_at": utcnow()},
        "$push": {"history": crm.hist("departed", f"Departed · {tr.hours_label(mins)} on site", ctx.actor(), at)}})
    await tr.timeline(ctx.company_id, ctx.user_id, geo.local_date(ctx.company.timezone, at), at, "visit_departed",
                      f"Left {m['customer_name']}", meeting_id=mid)
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


# ---------------- Report ----------------
class FollowUpRepeat(BaseModel):
    freq: str  # weekly | monthly
    until: Optional[str] = None


class FollowUpBody(BaseModel):
    date: str
    time: str
    remarks: str = ""
    responsible_id: Optional[str] = None
    repeat: Optional[FollowUpRepeat] = None


class ReportIn(BaseModel):
    notes: str = ""
    work_completed: str = ""
    requirements: str = ""
    outcome: Optional[str] = None
    follow_up: Optional[FollowUpBody] = None
    at: Optional[datetime] = None
    client_id: Optional[str] = None
    queued: bool = False
    custom_answers: Optional[dict] = None  # Phase 8 custom form answers {field_id: value}


async def validate_follow_up(ctx: Ctx, fu: FollowUpBody) -> tuple[datetime, str, str]:
    due = local_dt(ctx.company.timezone, fu.date, fu.time)
    if due <= utcnow():
        raise bad("Follow-up date must be in the future")
    rid = fu.responsible_id or ctx.user_id
    if ctx.role == FE and rid != ctx.user_id:
        raise HTTPException(status_code=403, detail="You can only assign follow-ups to yourself")
    person = await ensure_visible(ctx, rid)
    return due, rid, person.name


async def insert_follow_up(ctx: Ctx, customer_id: str, customer_name: str, meeting_id: Optional[str],
                           fu: FollowUpBody, due: datetime, rid: str, rname: str) -> dict:
    now = utcnow()
    doc = {"company_id": ctx.company_id, "customer_id": customer_id, "customer_name": customer_name,
           "meeting_id": meeting_id, "due_at": due, "date": fu.date, "time": geo.hhmm(ctx.company.timezone, due),
           "remarks": fu.remarks.strip(), "responsible_id": rid, "responsible_name": rname, "status": "open",
           "created_by": ctx.actor(), "is_demo": False, "created_at": now, "updated_at": now,
           "repeat": fu.repeat.model_dump() if fu.repeat else None}
    res = await db.follow_ups.insert_one(doc)
    doc["_id"] = res.inserted_id
    return doc


@router.post("/meetings/{mid}/report")
async def submit_report(mid: str, body: ReportIn, ctx: Ctx = Depends(get_ctx)):
    m = await crm.ensure_meeting(ctx, mid)
    own(ctx, m)
    if body.outcome and body.outcome not in crm.OUTCOMES:
        raise bad(f"Unknown outcome '{body.outcome}'. Use one of: {', '.join(crm.OUTCOMES)}", 422)
    if m.get("report"):
        if body.client_id and m["report"].get("client_id") == body.client_id:
            return await detail(ctx, m)
        raise HTTPException(status_code=409, detail="This report has been submitted and is read-only")
    if not m.get("arrival"):
        raise bad("Mark arrival before submitting a report")
    if not body.notes.strip() or not body.outcome:
        raise bad("Add notes and an outcome to complete this visit")
    if m["status"] not in ("in_progress", "report_pending"):
        raise bad("This visit can't take a report")
    fu = None
    if body.outcome == "follow_up_needed" and not body.follow_up:
        raise bad("Add a follow-up date and time")
    if body.follow_up:
        fu = await validate_follow_up(ctx, body.follow_up)
    from routers.hr import form_for_meeting, validate_answers
    form = await form_for_meeting(m)
    fids = {str(x["_id"]) async for x in db.files.find({"owner_type": "meeting", "owner_id": str(m["_id"]), "is_deleted": False}, {"_id": 1})} if form else set()
    custom = validate_answers(form, body.custom_answers or {}, fids) if form else None  # REQ-369 required fields server-side
    at = max(action_time(body.at), m["arrival"]["at"])
    report = {"custom": custom, "notes": body.notes.strip(), "work_completed": body.work_completed.strip(),
              "requirements": body.requirements.strip(), "outcome": body.outcome, "submitted_at": at,
              "submitted_by": ctx.actor(), "synced_later": body.queued, "client_id": body.client_id,
              "transcript": (m.get("ai_fill") or {}).get("transcript") or None}
    upd: dict = {"status": "completed", "report": report, "updated_at": utcnow()}
    events = []
    if not m.get("departure"):
        mins = int((at - m["arrival"]["at"]).total_seconds() // 60)
        upd["departure"] = {"at": at, "lat": None, "lng": None, "distance_m": None, "time_on_site_min": mins,
                            "auto": True, "synced_later": body.queued}
        events.append(crm.hist("departed", f"Departure recorded with the report · {tr.hours_label(mins)} on site", ctx.actor(), at))
    events.append(crm.hist("report", f"Report submitted · {crm.OUTCOMES[body.outcome]}", ctx.actor(), at))
    res = await db.meetings.update_one({"_id": m["_id"], "report": None}, {"$set": upd, "$push": {"history": {"$each": events}}})
    if not res.modified_count:
        res = await db.meetings.update_one({"_id": m["_id"], "report": {"$exists": False}}, {"$set": upd, "$push": {"history": {"$each": events}}})
    if res.modified_count and fu:
        await insert_follow_up(ctx, m["customer_id"], m["customer_name"], mid, body.follow_up, *fu)
    from services import alerts as _alerts
    await _alerts.on_report(mid)
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


class ReportEdit(BaseModel):
    notes: Optional[str] = None
    work_completed: Optional[str] = None
    requirements: Optional[str] = None
    outcome: Optional[str] = None


@router.patch("/meetings/{mid}/report")
async def edit_report(mid: str, body: ReportEdit, ctx: Ctx = Depends(get_ctx)):
    m = await crm.ensure_meeting(ctx, mid)
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Submitted reports are read-only")
    rep = m.get("report")
    if not rep:
        raise bad("There is no report to edit")
    upd = {k: v.strip() if isinstance(v, str) and k != "outcome" else v for k, v in body.model_dump(exclude_none=True).items()}
    if "outcome" in upd and upd["outcome"] not in crm.OUTCOMES:
        raise bad(f"Unknown outcome '{upd['outcome']}'. Use one of: {', '.join(crm.OUTCOMES)}", 422)
    if "notes" in upd and not upd["notes"]:
        raise bad("Add notes and an outcome to complete this visit")
    changed = {k: v for k, v in upd.items() if rep.get(k) != v}
    if not changed:
        return await detail(ctx, m)
    now = utcnow()
    await db.meetings.update_one({"_id": m["_id"]}, {
        "$set": {**{f"report.{k}": v for k, v in changed.items()}, "report.edited_at": now,
                 "report.edited_by": ctx.actor(), "updated_at": now},
        "$push": {"history": crm.hist("report_edited", f"Report edited by {ctx.user.name}", ctx.actor(), now)}})
    await audit.record(ctx.company_id, audit.REPORT_EDITED, actor=ctx.actor(),
                       target={"type": "meeting", "id": mid, "name": f"{m['customer_name']} · {m['employee_name']}"},
                       before={k: rep.get(k) for k in changed}, after=changed)
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


# ---------------- Follow-ups ----------------
class FollowUpIn(FollowUpBody):
    customer_id: str
    meeting_id: Optional[str] = None


class FollowUpPatch(BaseModel):
    status: Optional[str] = None
    remarks: Optional[str] = None


@router.get("/follow-ups")
async def list_follow_ups(scope: str = "my", ctx: Ctx = Depends(get_ctx)):
    tz = ctx.company.timezone
    now = utcnow()
    if scope == "team":
        if ctx.role == FE:
            raise HTTPException(status_code=403, detail="Only managers can view team follow-ups")
        ids = [i for i in await visible_user_ids(ctx) if i != ctx.user_id]
        flt: dict = {"company_id": ctx.company_id, "responsible_id": {"$in": ids}}
    else:
        flt = {"company_id": ctx.company_id, "responsible_id": ctx.user_id}
    active = await db.follow_ups.find({**flt, "status": {"$in": ["open", "in_progress"]}}).sort("due_at", 1).to_list(500)
    closed = await db.follow_ups.find({**flt, "status": {"$in": ["done", "cancelled"]}}).sort("updated_at", -1).to_list(50)
    items = [crm.follow_up_out(f, tz, now) for f in active + closed]
    return {"scope": scope, "overdue_count": sum(1 for i in items if i["overdue"]),
            "open_count": len(active), "items": items}


@router.post("/follow-ups", status_code=201)
async def create_follow_up(body: FollowUpIn, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, body.customer_id)
    if body.meeting_id:
        await crm.ensure_meeting(ctx, body.meeting_id)
    due, rid, rname = await validate_follow_up(ctx, body)
    doc = await insert_follow_up(ctx, str(c["_id"]), c["name"], body.meeting_id, body, due, rid, rname)
    return crm.follow_up_out(doc, ctx.company.timezone, utcnow())


@router.patch("/follow-ups/{fid}")
async def update_follow_up(fid: str, body: FollowUpPatch, ctx: Ctx = Depends(get_ctx)):
    f = await db.follow_ups.find_one({"_id": to_oid(fid), "company_id": ctx.company_id})
    if not f:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    if f["responsible_id"] != ctx.user_id:
        if ctx.role == FE:
            raise HTTPException(status_code=403, detail="This follow-up belongs to someone else")
        await ensure_visible(ctx, f["responsible_id"])
    upd: dict = {"updated_at": utcnow()}
    if body.status is not None:
        if body.status not in crm.FOLLOW_UP_STATUSES:
            raise bad("Choose a status")
        upd["status"] = body.status
    if body.remarks is not None:
        upd["remarks"] = body.remarks.strip()
    await db.follow_ups.update_one({"_id": f["_id"]}, {"$set": upd})
    if upd.get("status") == "done" and f.get("repeat") and not f.get("next_id"):
        await next_occurrence(ctx, f)
    if upd.get("status") in ("done", "cancelled"):
        from services import alerts as _alerts
        await _alerts.on_follow_up_closed(fid)
    return crm.follow_up_out(await db.follow_ups.find_one({"_id": f["_id"]}), ctx.company.timezone, utcnow())


def repeat_date(d: str, freq: str) -> str:
    x = date_cls.fromisoformat(d)
    if freq == "weekly":
        return (x + timedelta(days=7)).isoformat()
    y, mo = (x.year + (x.month // 12), x.month % 12 + 1)
    return date_cls(y, mo, min(x.day, calendar.monthrange(y, mo)[1])).isoformat()


async def next_occurrence(ctx: Ctx, f: dict) -> None:
    """REQ-234: marking a repeating follow-up Done creates the next one (Open)."""
    r = f["repeat"]
    nd = repeat_date(f["date"], r["freq"])
    if r.get("until") and nd > r["until"]:
        return
    now = utcnow()
    copy = {k: v for k, v in f.items() if k not in ("_id", "next_id", "planned_meeting_id")}
    copy.update({"date": nd, "due_at": local_dt(ctx.company.timezone, nd, f["time"]), "status": "open",
                 "previous_id": str(f["_id"]), "created_at": now, "updated_at": now})
    res = await db.follow_ups.insert_one(copy)
    await db.follow_ups.update_one({"_id": f["_id"]}, {"$set": {"next_id": str(res.inserted_id)}})


# ---------------- History ----------------
@router.get("/visits/history")
async def visit_history(employee: Optional[str] = None, date_from: Optional[str] = Query(None, alias="from"),
                        date_to: Optional[str] = Query(None, alias="to"), ctx: Ctx = Depends(get_ctx)):
    await crm.mark_missed(ctx.company)
    emp = await ensure_visible(ctx, employee or ctx.user_id)
    tz = ctx.company.timezone
    flt: dict = {"company_id": ctx.company_id, "employee_id": emp.id,
                 "status": {"$in": ["completed", "report_pending", "in_progress", "missed", "cancelled"]}}
    if date_from or date_to:
        flt["date"] = {k: v for k, v in (("$gte", date_from), ("$lte", date_to)) if v}
    docs = await db.meetings.find(flt).sort("start_at", -1).to_list(500)
    return {"employee": {"id": emp.id, "name": emp.name}, "items": [crm.meeting_out(m, tz) for m in docs]}
