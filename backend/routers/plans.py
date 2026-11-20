"""Day plans: start point, ordering, optimisation, ETAs, approval, live recalculation, AI drafts, carry-forward."""
from datetime import date as date_cls, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, require_roles, to_oid
from core.models import ADMIN, FE, SA, Company, User, utcnow
from services import ai_plan, audit, crm, geo, notify, optimizer, routing
from services import tracking as tr
from services import webscope
from services.people import bad
from services.visibility import ensure_visible

router = APIRouter(tags=["plans"])
STATUS_LABELS = {"draft": "Draft", "submitted": "Submitted", "approved": "Approved",
                 "approved_with_changes": "Approved with changes", "changes_requested": "Changes requested"}
DONE = ("completed", "report_pending", "in_progress", "missed")


def mins_of(tz: str, at: datetime) -> float:
    start, _ = geo.day_bounds(tz, geo.local_date(tz, at))
    return (at - start).total_seconds() / 60


def resolve_date(tz: str, d: str) -> str:
    today = geo.local_date(tz, utcnow())
    if d == "today":
        return today
    if d == "tomorrow":
        return (date_cls.fromisoformat(today) + timedelta(days=1)).isoformat()
    try:
        return date_cls.fromisoformat(d).isoformat()
    except ValueError:
        raise bad("Use today, tomorrow or YYYY-MM-DD")


def short_date(d: str) -> str:
    return date_cls.fromisoformat(d).strftime("%d %b")


async def get_plan(company: Company, emp: User, d: str) -> dict:
    p = await db.plans.find_one({"company_id": company.id, "employee_id": emp.id, "date": d})
    if p:
        return p
    s = tr.settings_for(company)
    doc = {"company_id": company.id, "employee_id": emp.id, "employee_name": emp.name, "date": d,
           "start_point": "office", "start_time": s["start"], "travel_mode": s["default_travel_mode"], "mode": s["default_plan_mode"],
           "order": [], "excluded": [], "status": "draft", "approval": None, "update_note": None,
           "needs_rescheduling": [], "comparisons": {}, "optimised": None, "why": None, "late": None,
           "created_at": utcnow(), "updated_at": utcnow()}
    try:
        res = await db.plans.insert_one(doc)
        doc["_id"] = res.inserted_id
        return doc
    except Exception:
        return await db.plans.find_one({"company_id": company.id, "employee_id": emp.id, "date": d})


async def start_coords(company: Company, emp: User, plan: dict) -> tuple[Optional[tuple[float, float]], str]:
    sp = plan["start_point"]
    if sp == "home":
        hb = emp.home_base or {}
        return ((hb["lat"], hb["lng"]), "Home base") if hb.get("lat") is not None else (None, "Home base not set")
    if sp == "current":
        st = await db.tracking_state.find_one({"user_id": emp.id})
        lp = (st or {}).get("last_point")
        return ((lp["lat"], lp["lng"]), "Current location") if lp else (None, "No current location yet")
    q = {"company_id": company.id, "type": "office"}
    g = (await db.geofences.find_one({**q, "region_ids": {"$in": emp.region_ids}}) if emp.region_ids else None) or await db.geofences.find_one(q)
    return ((g["lat"], g["lng"]), g["name"]) if g else (None, "No office geofence")


async def plan_meetings(company_id: str, emp_id: str, d: str, plan: dict) -> list[dict]:
    ms = await db.meetings.find({"company_id": company_id, "employee_id": emp_id, "date": d,
                                 "status": {"$ne": "cancelled"}}).sort("start_at", 1).to_list(200)
    ms = [m for m in ms if str(m["_id"]) not in plan.get("excluded", [])]
    pos = {mid: i for i, mid in enumerate(plan.get("order", []))}
    return sorted(ms, key=lambda m: (pos.get(str(m["_id"]), 10_000), m["start_at"]))


def to_stops(ms: list[dict], tz: str) -> list[optimizer.Stop]:
    return [optimizer.Stop(id=str(m["_id"]), name=m["customer_name"], service_min=m["duration_min"],
                           fixed_start=mins_of(tz, m["start_at"]) if m["timing"] == "fixed" else None,
                           priority=m["priority"]) for m in ms]


async def live_origin(company: Company, emp: User, ms: list[dict], plan: dict) -> tuple[Optional[tuple], str]:
    st = await db.tracking_state.find_one({"user_id": emp.id})
    lp = (st or {}).get("last_point")
    if lp and lp.get("recorded_at") and utcnow() - lp["recorded_at"] < timedelta(minutes=15):
        return (lp["lat"], lp["lng"]), "From your latest position"
    done = [m for m in ms if m.get("arrival")]
    if done:
        last = max(done, key=lambda m: m["arrival"]["at"])
        return (last["lat"], last["lng"]), f"No recent position: from the last completed stop ({last['customer_name']})"
    pt, label = await start_coords(company, emp, plan)
    return pt, f"From {label}"


async def compute(company: Company, emp: User, plan: dict, ms: list[dict]) -> dict:
    """Schedule the current order. Today = live: remaining stops from the latest real position."""
    tz = company.timezone
    s = tr.settings_for(company)
    today = geo.local_date(tz, utcnow())
    is_today = plan["date"] == today
    remaining = [m for m in ms if not is_today or m["status"] == "planned"]
    start_min = geo.parse_hhmm(plan["start_time"]).hour * 60 + geo.parse_hhmm(plan["start_time"]).minute
    if is_today:
        origin, origin_label = await live_origin(company, emp, ms, plan)
        now_min = mins_of(tz, utcnow())
        if any(m["status"] != "planned" for m in ms) or now_min > start_min:
            start_min = max(start_min, now_min)
        if plan.get("late"):
            start_min = max(start_min, mins_of(tz, plan["late"]["at"]) + plan["late"]["minutes"])
    else:
        origin, label = await start_coords(company, emp, plan)
        origin_label = f"From {label}"
    day_end = geo.parse_hhmm(s["end"]).hour * 60 + geo.parse_hhmm(s["end"]).minute
    out = {"origin": {"label": origin_label, "lat": origin[0] if origin else None, "lng": origin[1] if origin else None},
           "remaining_ids": [str(m["_id"]) for m in remaining], "route_error": None, "sim": None, "matrix": None}
    if not remaining:
        return out
    if not origin:
        out["route_error"] = f"Choose a start point: {origin_label.replace('From ', '')}"
        return out
    pts = [origin] + [(m["lat"], m["lng"]) for m in remaining]
    day0, _ = geo.day_bounds(tz, plan["date"])
    depart_at = max(day0 + timedelta(minutes=start_min), utcnow())
    try:
        dur, dist = await routing.matrix(pts, plan["travel_mode"], depart_at)
    except routing.RouteUnavailable as e:
        out["route_error"] = e.message
        return out
    stops = to_stops(remaining, tz)
    out.update({"matrix": (dur, dist), "stops": stops, "start_min": start_min, "day_end": day_end, "points": pts, "depart_at": depart_at})
    out["sim"] = optimizer.simulate(list(range(len(stops))), stops, dur, dist, start_min, day_end)
    return out


def totals(sim: dict) -> dict:
    hh = optimizer.hhmm
    return {"km": round(sim["km"], 1), "drive_min": round(sim["drive_min"]), "site_min": round(sim["site_min"]),
            "depart": hh(sim["depart_min"]), "day_end": hh(sim["end_min"])}


async def render(ctx: Ctx, emp: User, plan: dict, with_route: bool = False) -> dict:
    company = ctx.company
    tz = company.timezone
    s = tr.settings_for(company)
    ms = await plan_meetings(company.id, emp.id, plan["date"], plan)
    c = await compute(company, emp, plan, ms)
    sim, hh = c["sim"], optimizer.hhmm
    rows = {r["id"]: r for r in (sim or {}).get("rows", [])}
    conflicts = {x["stop_id"]: x["message"] for x in (sim or {}).get("conflicts", [])}
    today = geo.local_date(tz, utcnow()) == plan["date"]
    stops = []
    for i, m in enumerate(ms):
        mid = str(m["_id"])
        r = rows.get(mid)
        late_msg = None
        if today and r and m["timing"] == "fixed" and r["late_min"] > 0.5:
            late_msg = f"Late for {m['customer_name']} by {round(r['late_min'])} min"
        stops.append({
            "position": i + 1, "meeting": crm.meeting_out(m, tz), "done": mid not in c["remaining_ids"],
            "eta": hh(r["eta_min"]) if r else None, "leave_by": hh(r["leave_by_min"]) if r else None,
            "start": hh(r["start_min"]) if r else None, "end": hh(r["end_min"]) if r else None,
            "travel_km": round(r["travel_km"], 1) if r else None, "travel_min": round(r["travel_min"]) if r else None,
            "conflict": late_msg or conflicts.get(mid),
        })
    route = None
    if with_route and c.get("points") and not c["route_error"]:
        try:
            route = await routing.polyline(c["points"], plan["travel_mode"], c["depart_at"])
        except routing.RouteUnavailable as e:
            c["route_error"] = e.message
    pending = await db.follow_ups.find({"company_id": company.id, "responsible_id": emp.id, "status": {"$in": ["open", "in_progress"]},
                                        "date": {"$lte": plan["date"]}, "planned_meeting_id": None}).sort("due_at", 1).to_list(50)
    ex_ids = [to_oid(x) for x in plan.get("excluded", [])]
    removed = await db.meetings.find({"_id": {"$in": ex_ids}, "status": "planned"}).sort("start_at", 1).to_list(100) if ex_ids else []
    nr_ids = [to_oid(x["meeting_id"]) for x in plan.get("needs_rescheduling", [])]
    nr_live = {str(m["_id"]) for m in await db.meetings.find({"_id": {"$in": nr_ids}, "status": {"$in": ["planned", "missed"]}}, {"_id": 1}).to_list(100)} if nr_ids else set()
    now = utcnow()
    return {
        "id": str(plan["_id"]), "employee": {"id": emp.id, "name": emp.name}, "date": plan["date"], "is_today": today,
        "start_point": plan["start_point"], "start_time": plan["start_time"], "travel_mode": plan["travel_mode"], "mode": plan["mode"],
        "home_base": emp.home_base, "origin": c["origin"], "route_error": c["route_error"],
        "totals": totals(sim) if sim else None, "comparisons": plan.get("comparisons") or {}, "optimised": plan.get("optimised"),
        "optimiser_label": routing.optimizer_label(), "why": plan.get("why"),
        "conflicts": [s_["conflict"] for s_ in stops if s_["conflict"]],
        "stops": stops, "route": route,
        "needs_rescheduling": [x for x in plan.get("needs_rescheduling", []) if x["meeting_id"] in nr_live],
        "removed": [{"meeting_id": str(m["_id"]), "customer_name": m["customer_name"], "start_time": m["start_time"]} for m in removed],
        "pending_tasks": [crm.follow_up_out(f, tz, now) for f in pending],
        "status": plan["status"], "status_label": STATUS_LABELS[plan["status"]], "approval": plan.get("approval"),
        "update_note": plan.get("update_note"), "approval_required": s["plans_require_approval"],
        "late": {"minutes": plan["late"]["minutes"]} if plan.get("late") else None,
        "can_approve": ctx.role != FE and ctx.user_id != emp.id,
    }


async def access(ctx: Ctx, employee_id: str, d: str) -> tuple[User, dict]:
    emp = await ensure_visible(ctx, employee_id)
    return emp, await get_plan(ctx.company, emp, resolve_date(ctx.company.timezone, d))


async def touched(ctx: Ctx, emp: User, plan: dict, upd: dict) -> None:
    """Persist a plan change and apply the approval status rules (REQ-187, REQ-189)."""
    st = plan["status"]
    if ctx.user_id == emp.id and st in ("approved", "approved_with_changes") and tr.settings_for(ctx.company)["plans_require_approval"]:
        upd.update({"status": "submitted", "update_note": None})
    elif ctx.user_id != emp.id and st == "submitted":
        upd.update({"status": "approved_with_changes", "update_note": f"Plan updated by {ctx.user.name}",
                    "approval": {"by": ctx.actor(), "at": utcnow().isoformat(), "comment": None}})
    upd["updated_at"] = utcnow()
    await db.plans.update_one({"_id": plan["_id"]}, {"$set": upd})
    plan.update(upd)
    if upd.get("status") == "approved_with_changes" and st == "submitted":
        await review_notice(ctx, emp, plan, "approved_with_changes", None)


async def review_notice(ctx: Ctx, emp: User, plan: dict, status: str, comment: Optional[str]) -> None:
    """Tell the employee about a supervisor's plan review (BUG-P6-2); in-app + WebSocket via notify.send."""
    who = ctx.user.name
    title = {"approved": f"Plan approved by {who}", "approved_with_changes": f"Plan updated by {who}",
             "changes_requested": f"Changes requested by {who}: {comment}"}[status]
    await notify.send(ctx.company_id, emp.id, f"plan_{status}", title, f"Your plan for {plan['date']}",
                      link={"type": "plan", "id": emp.id, "date": plan["date"]}, tz=ctx.company.timezone)


# ---------------- Read / settings ----------------
@router.get("/plans/awaiting-approval")
async def awaiting(ctx: Ctx = Depends(get_ctx)):
    from services.visibility import visible_user_ids
    ids = [i for i in await visible_user_ids(ctx) if i != ctx.user_id]
    docs = await db.plans.find({"company_id": ctx.company_id, "employee_id": {"$in": ids}, "status": "submitted"}).sort("date", 1).to_list(200)
    return {"items": [{"id": str(p["_id"]), "employee": {"id": p["employee_id"], "name": p["employee_name"]}, "date": p["date"],
                       "stops": len(p.get("order") or [])} for p in docs]}


@router.get("/plans/{employee_id}/{d}")
async def read_plan(employee_id: str, d: str, route: bool = False, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    return await render(ctx, emp, plan, with_route=route)


class PlanSettings(BaseModel):
    start_point: Optional[str] = None
    start_time: Optional[str] = None
    travel_mode: Optional[str] = None
    mode: Optional[str] = None


@router.patch("/plans/{employee_id}/{d}")
async def update_plan(employee_id: str, d: str, body: PlanSettings, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    upd = body.model_dump(exclude_none=True)
    if upd.get("start_point") not in (None, "office", "home", "current"):
        raise bad("Choose Office, Home base or Current location")
    if upd.get("start_point") == "home" and not (emp.home_base or {}).get("lat"):
        raise bad("Set a Home base on Profile first")
    if upd.get("travel_mode") not in (None, "car", "two_wheeler"):
        raise bad("Choose Car or Two-wheeler")
    if upd.get("mode") not in (None, "shortest", "fastest", "balanced"):
        raise bad("Choose a mode")
    if "start_time" in upd:
        try:
            geo.parse_hhmm(upd["start_time"])
        except Exception:
            raise bad("Enter the start time as HH:MM")
    await touched(ctx, emp, plan, upd)
    return await render(ctx, emp, plan)


# ---------------- Optimise / reorder ----------------
class OptimiseIn(BaseModel):
    mode: Optional[str] = None


@router.post("/plans/{employee_id}/{d}/optimise")
async def optimise(employee_id: str, d: str, body: OptimiseIn, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    mode = body.mode or plan["mode"]
    if mode not in ("shortest", "fastest", "balanced"):
        raise bad("Choose a mode")
    plan["mode"] = mode
    ms = await plan_meetings(ctx.company_id, emp.id, plan["date"], plan)
    c = await compute(ctx.company, emp, plan, ms)
    if c["route_error"]:
        raise HTTPException(status_code=503, detail=c["route_error"])
    if not c.get("stops"):
        raise bad("There are no stops to optimise")
    dur, dist = c["matrix"]
    best = optimizer.optimise(c["stops"], dur, dist, c["start_min"], c["day_end"], mode)
    remaining = [c["remaining_ids"][i] for i in best]
    done = [str(m["_id"]) for m in ms if str(m["_id"]) not in c["remaining_ids"]]
    sim = optimizer.simulate(best, c["stops"], dur, dist, c["start_min"], c["day_end"])
    t = totals(sim)
    comps = {**(plan.get("comparisons") or {}), mode: t}
    await touched(ctx, emp, plan, {"order": done + remaining, "mode": mode, "comparisons": comps, "why": None,
                                   "optimised": {"label": routing.optimizer_label(), "mode": mode, "at": utcnow().isoformat()}})
    return await render(ctx, emp, plan)


class OrderIn(BaseModel):
    meeting_ids: list[str]


@router.put("/plans/{employee_id}/{d}/order")
async def reorder(employee_id: str, d: str, body: OrderIn, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    ms = await plan_meetings(ctx.company_id, emp.id, plan["date"], plan)
    ids = [str(m["_id"]) for m in ms]
    if sorted(body.meeting_ids) != sorted(ids):
        raise bad("The order must contain each stop exactly once")
    await touched(ctx, emp, plan, {"order": body.meeting_ids, "why": None})
    return await render(ctx, emp, plan)


@router.post("/plans/{employee_id}/{d}/stops/{mid}/remove")
async def remove_stop(employee_id: str, d: str, mid: str, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    m = await db.meetings.find_one({"_id": to_oid(mid), "company_id": ctx.company_id, "employee_id": emp.id, "date": plan["date"]})
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found in this plan")
    if m["timing"] == "fixed":
        raise bad("Fixed meetings stay in the plan. Reschedule or cancel the meeting instead.")
    # keep its slot in "order" so "Add back" returns it to the same place
    await touched(ctx, emp, plan, {"excluded": list({*plan.get("excluded", []), mid})})
    return await render(ctx, emp, plan)


@router.post("/plans/{employee_id}/{d}/stops/{mid}/restore")
async def restore_stop(employee_id: str, d: str, mid: str, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    if mid not in plan.get("excluded", []):
        raise bad("This meeting is already in the plan")
    await touched(ctx, emp, plan, {"excluded": [x for x in plan.get("excluded", []) if x != mid]})
    return await render(ctx, emp, plan)


@router.post("/plans/{employee_id}/{d}/needs-rescheduling/{mid}/dismiss")
async def dismiss_reschedule(employee_id: str, d: str, mid: str, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    rest = [x for x in plan.get("needs_rescheduling", []) if x["meeting_id"] != mid]
    await db.plans.update_one({"_id": plan["_id"]}, {"$set": {"needs_rescheduling": rest}})
    plan["needs_rescheduling"] = rest
    return await render(ctx, emp, plan)


@router.post("/plans/{employee_id}/{d}/pending/{fid}/add")
async def add_pending(employee_id: str, d: str, fid: str, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    f = await db.follow_ups.find_one({"_id": to_oid(fid), "company_id": ctx.company_id, "responsible_id": emp.id})
    if not f:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    mid = await meeting_from_follow_up(ctx, emp, plan, f)
    await touched(ctx, emp, plan, {"order": plan.get("order", []) + [mid]})
    return await render(ctx, emp, plan)


async def meeting_from_follow_up(ctx: Ctx, emp: User, plan: dict, f: dict) -> str:
    c = await crm.ensure_customer(ctx, f["customer_id"])
    site = next((s for s in c.get("sites", []) if s.get("lat") is not None), None)
    if not site:
        raise bad("Add a map location for this site")
    tz = ctx.company.timezone
    day0, _ = geo.day_bounds(tz, plan["date"])
    t = geo.parse_hhmm(plan["start_time"])
    start = day0 + timedelta(hours=t.hour, minutes=t.minute)
    now = utcnow()
    doc = {"company_id": ctx.company_id, "customer_id": str(c["_id"]), "customer_name": c["name"], "site_id": site["id"],
           "site_name": site.get("name"), "address": site.get("address"), "lat": site["lat"], "lng": site["lng"],
           "radius_m": site.get("radius_m") or 150, "contact": None, "purpose": f"Follow-up: {f.get('remarks') or 'visit'}",
           "priority": "high", "status": "planned", "date": plan["date"], "start_time": geo.hhmm(tz, start), "start_at": start,
           "end_at": start + timedelta(minutes=30), "duration_min": 30, "timing": "flexible", "employee_id": emp.id,
           "employee_name": emp.name, "sequence": None, "eta_at": None, "recurrence_id": None, "carried_from_id": None,
           "follow_up_id": str(f["_id"]), "history": [crm.hist("created", f"Added from a follow-up by {ctx.user.name}", ctx.actor(), now)],
           "is_demo": False, "created_by": ctx.user_id, "created_at": now, "updated_at": now}
    res = await db.meetings.insert_one(doc)
    await db.follow_ups.update_one({"_id": f["_id"]}, {"$set": {"planned_meeting_id": str(res.inserted_id), "status": "in_progress"}})
    return str(res.inserted_id)


# ---------------- Approval ----------------
@router.post("/plans/{employee_id}/{d}/submit")
async def submit(employee_id: str, d: str, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    await db.plans.update_one({"_id": plan["_id"]}, {"$set": {"status": "submitted", "update_note": None, "updated_at": utcnow()}})
    plan.update({"status": "submitted", "update_note": None})
    return await render(ctx, emp, plan)


class ReviewIn(BaseModel):
    comment: str = ""


async def review(ctx: Ctx, employee_id: str, d: str, status: str, comment: Optional[str]):
    emp, plan = await access(ctx, employee_id, d)
    if ctx.role == FE or ctx.user_id == emp.id:
        raise HTTPException(status_code=403, detail="Only the employee's supervisor can review this plan")
    upd = {"status": status, "update_note": None, "approval": {"by": ctx.actor(), "at": utcnow().isoformat(), "comment": comment}, "updated_at": utcnow()}
    await db.plans.update_one({"_id": plan["_id"]}, {"$set": upd})
    plan.update(upd)
    await review_notice(ctx, emp, plan, status, comment)
    return await render(ctx, emp, plan)


@router.post("/plans/{employee_id}/{d}/approve")
async def approve(employee_id: str, d: str, ctx: Ctx = Depends(get_ctx)):
    return await review(ctx, employee_id, d, "approved", None)


@router.post("/plans/{employee_id}/{d}/request-changes")
async def request_changes(employee_id: str, d: str, body: ReviewIn, ctx: Ctx = Depends(get_ctx)):
    if not body.comment.strip():
        raise bad("Add a comment for the employee")
    return await review(ctx, employee_id, d, "changes_requested", body.comment.strip())


class LateIn(BaseModel):
    minutes: int


@router.post("/plans/{employee_id}/{d}/running-late")
async def running_late(employee_id: str, d: str, body: LateIn, ctx: Ctx = Depends(get_ctx)):
    emp, plan = await access(ctx, employee_id, d)
    if not 0 <= body.minutes <= 600:
        raise bad("Enter 0 to 600 minutes")
    await db.plans.update_one({"_id": plan["_id"]}, {"$set": {"late": {"minutes": body.minutes, "at": utcnow()} if body.minutes else None}})
    plan["late"] = {"minutes": body.minutes, "at": utcnow()} if body.minutes else None
    return await render(ctx, emp, plan)


# ---------------- AI ----------------
@router.post("/plans/{employee_id}/{d}/why")
async def why(employee_id: str, d: str, ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "why_order")
    emp, plan = await access(ctx, employee_id, d)
    view = await render(ctx, emp, plan)
    if view["route_error"] or not view["totals"]:
        raise HTTPException(status_code=503, detail=view["route_error"] or "Optimise the plan first")
    payload = {"mode": plan["mode"], "travel_mode": plan["travel_mode"], "start": view["origin"]["label"], "totals": view["totals"],
               "conflicts": view["conflicts"],
               "stops": [{"position": s["position"], "customer": s["meeting"]["customer"]["name"], "priority": s["meeting"]["priority_label"],
                          "timing": s["meeting"]["timing"], "fixed_start": s["meeting"]["start_time"] if s["meeting"]["timing"] == "fixed" else None,
                          "eta": s["eta"], "km": s["travel_km"], "minutes": s["travel_min"]} for s in view["stops"] if not s["done"]]}
    try:
        text = await ai_plan.explain(payload)
    except ai_plan.AIUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    if not text:
        raise HTTPException(status_code=422, detail="The AI explanation was dropped because it used numbers the engine didn't return")
    await db.plans.update_one({"_id": plan["_id"]}, {"$set": {"why": text}})
    return {"why": text}


class DraftIn(BaseModel):
    proposal: Optional[dict] = None  # test hook: skip the LLM and validate this proposal


@router.post("/plans/{employee_id}/{d}/ai-draft")
async def ai_draft(employee_id: str, d: str, body: DraftIn, ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "plan_ai")
    emp, plan = await access(ctx, employee_id, d)
    tz = ctx.company.timezone
    ms = await plan_meetings(ctx.company_id, emp.id, plan["date"], {**plan, "excluded": []})
    ms = [m for m in ms if m["status"] == "planned"]
    fus = await db.follow_ups.find({"company_id": ctx.company_id, "responsible_id": emp.id, "status": {"$in": ["open", "in_progress"]},
                                    "planned_meeting_id": None}).to_list(50)
    scope_ids = set(await db.customers.distinct("_id", await crm.customer_filter(ctx)))
    scope_ids = {str(x) for x in scope_ids}
    s = tr.settings_for(ctx.company)
    if body.proposal is not None:
        raw = body.proposal
    else:
        context = {"date": plan["date"], "working_hours": [s["start"], s["end"]], "employee": emp.name,
                   "meetings": [{"id": str(m["_id"]), "customer": m["customer_name"], "start": m["start_time"], "timing": m["timing"],
                                 "priority": m["priority"], "carried_forward": bool(m.get("carried_from_id")), "recurring": bool(m.get("recurrence_id"))} for m in ms],
                   "needs_rescheduling": [x["customer_name"] for x in plan.get("needs_rescheduling", [])],
                   "open_follow_ups": [{"follow_up_id": str(f["_id"]), "customer": f["customer_name"], "due": f["date"], "remarks": f.get("remarks")} for f in fus]}
        try:
            raw = await ai_plan.propose(context)
        except ai_plan.AIUnavailable as e:
            raise HTTPException(status_code=503, detail=str(e))
    v = ai_plan.validate_proposal(raw, ms, fus, scope_ids)
    by_id = {str(m["_id"]): m for m in ms}
    draft = {"company_id": ctx.company_id, "plan_id": str(plan["_id"]), "employee_id": emp.id, "date": plan["date"],
             "proposal": v, "raw": raw, "status": "draft", "created_by": ctx.actor(), "created_at": utcnow()}
    res = await db.ai_drafts.insert_one(draft)
    return {"id": str(res.inserted_id), "summary": v["summary"], "skipped": v["skipped"],
            "include": [{"meeting": crm.meeting_out(by_id[i], tz), "reason": v["reasons"].get(i, "")} for i in v["include"]],
            "excluded": [crm.meeting_out(m, tz) for m in ms if str(m["_id"]) not in v["include"]],
            "add_follow_ups": v["add_follow_ups"]}


class ApplyIn(BaseModel):
    drop: list[str] = []  # "Edit": Flexible stops the user dropped from the draft before applying


@router.post("/plans/{employee_id}/{d}/ai-draft/{draft_id}/apply")
async def apply_draft(employee_id: str, d: str, draft_id: str, body: ApplyIn = ApplyIn(), ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "plan_ai")
    emp, plan = await access(ctx, employee_id, d)
    dr = await db.ai_drafts.find_one({"_id": to_oid(draft_id), "plan_id": str(plan["_id"]), "status": "draft"})
    if not dr:
        raise HTTPException(status_code=404, detail="Draft not found")
    v = dr["proposal"]
    ms = await plan_meetings(ctx.company_id, emp.id, plan["date"], {**plan, "excluded": []})
    fixed = {str(m["_id"]) for m in ms if m["timing"] == "fixed"}
    v = {**v, "include": [i for i in v["include"] if i not in body.drop or i in fixed]}
    planned = [str(m["_id"]) for m in ms if m["status"] == "planned"]
    new_ids = []
    for a in v["add_follow_ups"]:
        f = await db.follow_ups.find_one({"_id": to_oid(a["follow_up_id"]), "planned_meeting_id": None})
        if f:
            new_ids.append(await meeting_from_follow_up(ctx, emp, plan, f))
    excluded = [i for i in planned if i not in v["include"]]
    await touched(ctx, emp, plan, {"excluded": excluded, "order": v["include"] + new_ids, "why": None})
    await db.ai_drafts.update_one({"_id": dr["_id"]}, {"$set": {"status": "applied", "applied_at": utcnow()}})
    await audit.record(ctx.company_id, audit.AI_PLAN_APPLIED, actor=ctx.actor(),
                       target={"type": "user", "id": emp.id, "name": emp.name}, meta={"date": plan["date"], "proposal": v})
    view = await render(ctx, emp, plan)
    if not view["route_error"] and len(view["stops"]) > 1:  # let the engine sequence the applied plan
        return await optimise(employee_id, d, OptimiseIn(mode=plan["mode"]), ctx)
    return view


@router.delete("/plans/{employee_id}/{d}/ai-draft/{draft_id}")
async def discard_draft(employee_id: str, d: str, draft_id: str, ctx: Ctx = Depends(get_ctx)):
    _, plan = await access(ctx, employee_id, d)
    await db.ai_drafts.update_one({"_id": to_oid(draft_id), "plan_id": str(plan["_id"])}, {"$set": {"status": "discarded"}})
    return {"ok": True}


# ---------------- Home base ----------------
class HomeBaseIn(BaseModel):
    lat: float
    lng: float
    address: str = ""


@router.get("/me/home-base")
async def get_home_base(ctx: Ctx = Depends(get_ctx)):
    u = await db.users.find_one({"_id": to_oid(ctx.user_id)}, {"home_base": 1})
    return {"home_base": (u or {}).get("home_base")}


@router.put("/me/home-base")
async def set_home_base(body: HomeBaseIn, ctx: Ctx = Depends(get_ctx)):
    hb = {"lat": body.lat, "lng": body.lng, "address": body.address.strip()}
    await db.users.update_one({"_id": to_oid(ctx.user_id)}, {"$set": {"home_base": hb}})
    return {"home_base": hb}


# ---------------- End of day / carry-forward ----------------
def next_working_day(s: dict, d: str) -> str:
    x = date_cls.fromisoformat(d)
    for _ in range(7):
        x += timedelta(days=1)
        if x.weekday() in s["working_days"]:
            return x.isoformat()
    return (date_cls.fromisoformat(d) + timedelta(days=1)).isoformat()


async def carry_forward(company: Company, d: str, employee_id: Optional[str] = None) -> dict:
    s = tr.settings_for(company)
    tz = company.timezone
    nxt = next_working_day(s, d)
    from services import hr
    while await hr.is_holiday(company, nxt):  # REQ-343: carry-forward skips holidays
        nxt = next_working_day(s, nxt)
    moved = flagged = 0
    flt = {"company_id": company.id, "date": d, "status": {"$in": ["planned", "missed"]}, "carried_to": None}
    if employee_id:  # test trigger scoped to one employee, so demo data stays untouched
        flt["employee_id"] = employee_id
    async for m in db.meetings.find(flt):
        now = utcnow()
        if m["timing"] == "fixed":
            emp = User.from_mongo(await db.users.find_one({"_id": to_oid(m["employee_id"])}))
            plan = await get_plan(company, emp, nxt)
            item = {"meeting_id": str(m["_id"]), "customer_name": m["customer_name"], "start_time": m["start_time"], "from_date": d}
            await db.plans.update_one({"_id": plan["_id"]}, {"$push": {"needs_rescheduling": item}})
            await db.meetings.update_one({"_id": m["_id"]}, {"$set": {"carried_to": "needs_rescheduling"}})
            flagged += 1
        elif s["auto_carry_forward"]:
            day0, _ = geo.day_bounds(tz, nxt)
            t = geo.parse_hhmm(m["start_time"])
            start = day0 + timedelta(hours=t.hour, minutes=t.minute)
            copy = {k: v for k, v in m.items() if k not in ("_id", "arrival", "departure", "report", "missed_at", "cancel", "carried_to")}
            copy.update({"date": nxt, "start_at": start, "end_at": start + timedelta(minutes=m["duration_min"]), "status": "planned",
                         "carried_from_id": str(m["_id"]), "carried_from_label": f"Carried forward from {short_date(d)}",
                         "history": [crm.hist("created", f"Carried forward from {short_date(d)}", None, now)], "created_at": now, "updated_at": now})
            res = await db.meetings.insert_one(copy)
            await db.meetings.update_one({"_id": m["_id"]}, {"$set": {"carried_to": str(res.inserted_id)}})
            moved += 1
    return {"date": d, "next_working_day": nxt, "carried_forward": moved, "needs_rescheduling": flagged}


async def end_of_day_all() -> None:
    from seed_crm import marker
    async for doc in db.companies.find({}):
        company = Company.from_mongo(doc)
        s = tr.settings_for(company)
        now = utcnow()
        d = geo.local_date(company.timezone, now)
        if date_cls.fromisoformat(d).weekday() not in s["working_days"]:
            continue
        end = geo.parse_hhmm(s["end"])
        if mins_of(company.timezone, now) >= end.hour * 60 + end.minute and await marker(f"eod:{company.id}:{d}"):
            await crm.mark_missed(company)
            await carry_forward(company, d)


class EodIn(BaseModel):
    date: Optional[str] = None
    employee_id: Optional[str] = None  # limit the test run to one employee's meetings


@router.post("/admin/end-of-day")
async def trigger_end_of_day(body: EodIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    """Test trigger: run carry-forward for a date (default today) now."""
    d = resolve_date(ctx.company.timezone, body.date or "today")
    return await carry_forward(ctx.company, d, body.employee_id)


@router.post("/admin/test/purge-locations")
async def purge_now(ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    """Test trigger: run the daily location-retention purge for this company now."""
    from services import retention
    return await retention.purge_company(ctx.company, actor=ctx.actor())


@router.post("/admin/test/run-reminders")
async def run_reminders(ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    """Test trigger: run the every-minute reminders job now for this company (idempotent)."""
    from services import reminders
    return {"sent": await reminders.run_company(ctx.company)}


class FailIn(BaseModel):
    enabled: bool


@router.post("/admin/test/ai-failure")
async def simulate_ai_failure(body: FailIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    """Test hook: make every AI call fail with "AI assistant is unavailable right now"."""
    ai_plan.SIMULATE_FAILURE["on"] = body.enabled
    return {"ai_failure_simulated": body.enabled}
