"""Urgent insertion + AI Emergency Dispatcher (Phase 5).

All ranking and numbers come from the deterministic engine; Claude only writes a one-line
reason that is validated to contain engine numbers only. Positions are the employee's latest
REAL GPS point (tracking_state, written only by the Phase 2 ingest), never invented.
"""
import asyncio
import json
import re
from datetime import timedelta
from typing import Optional

from core.db import db
from core.deps import Ctx, to_oid
from core.models import FE, Company, User, utcnow
from routers import plans
from services import ai_plan, geo, optimizer, routing
from services import tracking as tr
from services.visibility import visible_user_ids

STALE_MIN = 15
NO_KEY_LABEL = "km away (straight line) — road ETA unavailable"
NO_CANDIDATES = "No checked-in employees available nearby"


async def position(user_id: str) -> Optional[dict]:
    st = await db.tracking_state.find_one({"user_id": user_id})
    lp = (st or {}).get("last_point")
    return lp if lp and lp.get("lat") is not None and lp.get("recorded_at") else None


def age_min(lp: dict) -> int:
    return max(0, int((utcnow() - lp["recorded_at"]).total_seconds() // 60))


async def insertion_origin(company: Company, emp: User, ms: list[dict], plan: dict) -> tuple[Optional[tuple], str, bool]:
    """REQ-199/205: latest real position, else the last completed stop. Returns (point, note, stale)."""
    lp = await position(emp.id)
    if lp and age_min(lp) < STALE_MIN:
        return (lp["lat"], lp["lng"]), f"From the latest live position ({age_min(lp)} min old)", False
    age = f"live location {age_min(lp)} min old" if lp else "no live location today"
    done = [m for m in ms if m.get("arrival")]
    if done:
        last = max(done, key=lambda m: m["arrival"]["at"])
        return (last["lat"], last["lng"]), f"Using last known stop — {age}", True
    if lp:
        return (lp["lat"], lp["lng"]), f"Using last known position — {age}", True
    pt, label = await plans.start_coords(company, emp, plan)
    return pt, f"No live location — from {label}", True


def _rows(order: list[int], sim: dict, all_ms: list[dict]) -> list[dict]:
    out = []
    for i, r in zip(order, sim["rows"]):
        m = all_ms[i]
        out.append({"meeting_id": str(m["_id"]), "customer": m["customer_name"], "eta": optimizer.hhmm(r["eta_min"]),
                    "eta_min": r["eta_min"], "fixed_start": m["start_time"] if m["timing"] == "fixed" else None,
                    "late_min": round(r["late_min"])})
    return out


def _summary(sim: dict) -> dict:
    return {"km": round(sim["km"], 1), "drive_min": round(sim["drive_min"]), "day_end": optimizer.hhmm(sim["end_min"])}


def best_insertion(stops: list[optimizer.Stop], dur, dist, start_min: float, day_end: float, mode: str) -> dict:
    """Insert the last stop (the urgent one) as early as feasible without making a Fixed stop newly late;
    later stops are re-sequenced with the plan mode. Fixed start times are never changed (Q-33)."""
    u = len(stops) - 1
    base = list(range(u))
    prev = optimizer.simulate(base, stops, dur, dist, start_min, day_end)
    prev_late = {r["id"]: r["late_min"] for r in prev["rows"]}
    best = None
    for i in range(u + 1):
        prefix, suffix = base[:i], base[i:]
        head = optimizer.simulate(prefix + [u], stops, dur, dist, start_min, day_end)
        t_u = head["end_min"]
        if suffix:
            idx = [u + 1] + [j + 1 for j in suffix]
            sd = [[dur[a][b] for b in idx] for a in idx]
            sk = [[dist[a][b] for b in idx] for a in idx]
            sub = optimizer.optimise([stops[j] for j in suffix], sd, sk, t_u, day_end, mode)
            suffix = [suffix[k] for k in sub]
        order = prefix + [u] + suffix
        sim = optimizer.simulate(order, stops, dur, dist, start_min, day_end)
        new_late = []
        for j, r in zip(order, sim["rows"]):
            s = stops[j]
            extra = r["late_min"] - prev_late.get(s.id, 0.0)
            if s.fixed_start is not None and j != u and extra > 0.5:
                new_late.append({"stop_id": s.id, "name": s.name, "fixed_start": optimizer.hhmm(s.fixed_start), "late_min": round(r["late_min"])})
        total = sum(x["late_min"] for x in new_late)
        if best is None or total < best["total"] - 0.5:
            best = {"order": order, "sim": sim, "late": new_late, "total": total}
        if not new_late:
            break
    return {"prev_order": base, "prev": prev, **best}


async def preview(company: Company, emp: User, mtg: dict) -> dict:
    """Previous vs revised for inserting `mtg` into `emp`'s plan for its date."""
    tz = company.timezone
    s = tr.settings_for(company)
    d = mtg["date"]
    today = geo.local_date(tz, utcnow())
    plan = await plans.get_plan(company, emp, d)
    ms = [m for m in await plans.plan_meetings(company.id, emp.id, d, plan) if m["_id"] != mtg["_id"]]
    is_today = d == today
    remaining = [m for m in ms if m["status"] == "planned"] if is_today else ms
    done_ids = [str(m["_id"]) for m in ms if m not in remaining]
    t0 = geo.parse_hhmm(plan["start_time"])
    start_min = t0.hour * 60 + t0.minute
    stale = False
    if is_today:
        origin, note, stale = await insertion_origin(company, emp, ms, plan)
        start_min = max(start_min, plans.mins_of(tz, utcnow()))
    else:
        origin, label = await plans.start_coords(company, emp, plan)
        note = f"From {label}"
    e = geo.parse_hhmm(s["end"])
    day_end = e.hour * 60 + e.minute
    mid = str(mtg["_id"])
    out = {"employee": {"id": emp.id, "name": emp.name}, "date": d, "is_today": is_today, "origin_note": note,
           "stale": stale, "route_error": None, "previous": None, "revised": None, "conflicts": [], "conflict_details": [],
           "order": done_ids + [mid] + [str(m["_id"]) for m in remaining], "position": 1}
    if not origin:
        out["route_error"] = f"Choose a start point: {note}"
        return out
    all_ms = remaining + [mtg]
    pts = [origin] + [(m["lat"], m["lng"]) for m in all_ms]
    day0, _ = geo.day_bounds(tz, d)
    try:
        dur, dist = await routing.matrix(pts, plan["travel_mode"], max(day0 + timedelta(minutes=start_min), utcnow()))
    except routing.RouteUnavailable as exc:
        out["route_error"] = exc.message
        return out
    stops = plans.to_stops(all_ms, tz)
    b = best_insertion(stops, dur, dist, start_min, day_end, plan["mode"])
    prev_rows = _rows(b["prev_order"], b["prev"], all_ms)
    rev_rows = _rows(b["order"], b["sim"], all_ms)
    before = {r["meeting_id"]: r["eta_min"] for r in prev_rows}
    for r in rev_rows:
        r["new"] = r["meeting_id"] == mid
        r["changed"] = r["new"] or abs(r["eta_min"] - before.get(r["meeting_id"], r["eta_min"])) >= 1
    out.update({
        "previous": {**_summary(b["prev"]), "stops": prev_rows},
        "revised": {**_summary(b["sim"]), "stops": rev_rows},
        "conflict_details": b["late"],
        "conflicts": [f"Conflict: {emp.name} would be late for {x['name']} by {x['late_min']} min" for x in b["late"]],
        "order": done_ids + [str(all_ms[i]["_id"]) for i in b["order"]],
        "position": b["order"].index(len(all_ms) - 1) + 1,
    })
    return out


async def eligible(ctx: Ctx) -> list[tuple[User, dict]]:
    """REQ-206: in scope, active field employees, checked in today, consented, with a real position."""
    ids = [i for i in await visible_user_ids(ctx)]
    today = geo.local_date(ctx.company.timezone, utcnow())
    users = await db.users.find({"_id": {"$in": [to_oid(i) for i in ids]}, "company_id": ctx.company_id,
                                 "role": FE, "status": "active"}).to_list(500)
    uids = [str(u["_id"]) for u in users]
    checked = {a["user_id"] async for a in db.attendance.find({"company_id": ctx.company_id, "date": today, "user_id": {"$in": uids},
                                                                 "status": "checked_in", "is_sample": {"$ne": True}})}
    from services import hr
    on_leave = await hr.leave_user_ids(ctx.company_id, today)
    out = []
    for u in users:
        uid = str(u["_id"])
        if uid not in checked or uid in on_leave or not await tr.active_consent(uid):  # REQ-347 leave excluded
            continue
        lp = await position(uid)
        if lp:
            out.append((User.from_mongo(u), lp))
    return out


async def _activity(company: Company, uid: str) -> dict:
    tz = company.timezone
    today = geo.local_date(tz, utcnow())
    ms = await db.meetings.find({"company_id": company.id, "employee_id": uid, "date": today,
                                 "status": {"$in": ["planned", "in_progress"]}}).to_list(200)
    busy = next((m for m in ms if m["status"] == "in_progress"), None)
    busy_min = max(0, round((busy["end_at"] - utcnow()).total_seconds() / 60)) if busy else 0
    return {"status": f"In a meeting with {busy['customer_name']} until {geo.hhmm(tz, busy['end_at'])}" if busy else "Available",
            "busy_min": busy_min, "remaining_stops": sum(1 for m in ms if m["status"] == "planned")}


async def rank(ctx: Ctx, mtg: dict) -> dict:
    company = ctx.company
    cands = await eligible(ctx)
    if not cands:
        return {"candidates": [], "message": NO_CANDIDATES, "route_error": None}
    site = (mtg["lat"], mtg["lng"])
    cust = await db.customers.find_one({"_id": to_oid(mtg["customer_id"])}, {"assigned_employee_id": 1})
    assigned_id = (cust or {}).get("assigned_employee_id")
    route_error = None
    etas: dict[str, float] = {}
    try:
        pts = [site] + [(lp["lat"], lp["lng"]) for _, lp in cands]
        dur, _ = await routing.matrix(pts, "car", utcnow())
        etas = {u.id: dur[i + 1][0] / 60 for i, (u, _) in enumerate(cands)}
    except routing.RouteUnavailable as exc:
        route_error = exc.message
    acts = await asyncio.gather(*[_activity(company, u.id) for u, _ in cands])
    previews = await asyncio.gather(*[preview(company, u, mtg) for u, _ in cands]) if not route_error else [None] * len(cands)
    rows = []
    for (u, lp), act, pv in zip(cands, acts, previews):
        km = round(geo.haversine_m(lp["lat"], lp["lng"], *site) / 1000, 1)
        age = age_min(lp)
        conflicts = (pv or {}).get("conflicts") or []
        late = sum(x["late_min"] for x in (pv or {}).get("conflict_details") or [])
        travel = etas[u.id] if u.id in etas else km * 3  # no key: ~20 km/h straight-line proxy, never shown as an ETA
        score = travel + act["busy_min"] + 8 * act["remaining_stops"] + 2 * late + (60 if age >= STALE_MIN else 0) - (10 if u.id == assigned_id else 0)
        rows.append({"employee": {"id": u.id, "name": u.name}, "km": km, "distance_label": f"{km} {NO_KEY_LABEL}" if route_error else f"{km} km straight line",
                     "eta_min": round(etas[u.id]) if u.id in etas else None, "location_age_min": age,
                     "location_stale": age >= STALE_MIN, "status": act["status"], "busy_min": act["busy_min"],
                     "remaining_stops": act["remaining_stops"], "conflicts": conflicts, "assigned_employee": u.id == assigned_id,
                     "score": round(score, 1)})
    rows.sort(key=lambda r: (r["score"], r["employee"]["name"]))
    top = rows[:3]
    for i, r in enumerate(top):
        r["rank"] = i + 1
        r["reason"] = template_reason(r, route_error)
    ai_note = None
    from services import webscope
    try:
        if not webscope.ai_enabled(company, "dispatch_reason"):
            raise ai_plan.AIUnavailable(webscope.AI_OFF)
        reasons = await ai_reasons(top, route_error)
        for r in top:
            if reasons.get(str(r["rank"])):
                r["reason"], r["reason_source"] = reasons[str(r["rank"])], "ai"
    except ai_plan.AIUnavailable:
        ai_note = ai_plan.UNAVAILABLE if webscope.ai_enabled(company, "dispatch_reason") else webscope.AI_OFF
    return {"candidates": top, "message": None, "route_error": route_error, "ai_note": ai_note}


def facts(r: dict, route_error: Optional[str]) -> dict:
    f = {"rank": r["rank"], "name": r["employee"]["name"], "straight_line_km": r["km"], "location_age_min": r["location_age_min"],
         "status": r["status"], "remaining_stops_today": r["remaining_stops"], "conflicts": r["conflicts"],
         "is_customers_assigned_employee": r["assigned_employee"]}
    if not route_error:
        f["road_eta_min"] = r["eta_min"]
    if r["busy_min"]:
        f["busy_for_min"] = r["busy_min"]
    return f


def template_reason(r: dict, route_error: Optional[str]) -> str:
    parts = [f"{r['eta_min']} min by road" if r["eta_min"] is not None else f"{r['km']} km away in a straight line"]
    n = r["remaining_stops"]
    parts.append(f"{n} {'stop' if n == 1 else 'stops'} left today")
    if r["busy_min"]:
        parts.append(f"busy for {r['busy_min']} min")
    if r["assigned_employee"]:
        parts.append("handles this customer")
    if r["conflicts"]:
        parts.append("would delay a Fixed meeting")
    return ", ".join(parts).capitalize()


async def ai_reasons(top: list[dict], route_error: Optional[str]) -> dict[str, str]:
    payload = [facts(r, route_error) for r in top]
    system = ("You write one short line (max 18 words) per candidate explaining why a dispatcher might send them to an urgent "
              "field visit. Use ONLY numbers that appear in that candidate's JSON, copied exactly; never compute or invent numbers. "
              "Never mention road ETA if it is missing. Reply with JSON only: {\"reasons\": {\"<rank>\": \"...\"}}.")
    text = await ai_plan.ask(system, json.dumps(payload, ensure_ascii=False))
    m = re.search(r"\{.*\}", text, re.S)
    try:
        raw = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        raw = {}
    out = {}
    for f in payload:
        line = str((raw.get("reasons") or {}).get(str(f["rank"]), "")).strip()
        if line and len(line) <= 200 and ai_plan.numbers_in(line) <= ai_plan.allowed_numbers(f):
            out[str(f["rank"])] = line
    return out
