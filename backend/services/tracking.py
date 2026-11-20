"""Attendance + GPS tracking domain: settings, consent, ingest, live status, exceptions."""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from pymongo.errors import DuplicateKeyError

from core.db import db
from core.deps import to_oid
from core.models import Company, utcnow
from core.realtime import hub
from services import geo

log = logging.getLogger(__name__)
CONSENT_VERSION = "2026-09-v1"

SETTINGS_DEFAULTS = {
    "working_days": [0, 1, 2, 3, 4, 5],  # Mon..Sat (Mon=0)
    "start": "09:00",
    "end": "19:00",
    "interval_s": 60,
    "min_distance_m": 25,
    "geofence_radius_m": 150,
    "inactivity_min": 30,
    "low_accuracy_m": 100,
    # advanced (shorten for testing)
    "no_signal_extra_min": 5,
    "outside_work_area_min": 10,
    "poor_accuracy_min": 10,
    "missed_visit_grace_min": 60,
    "auto_carry_forward": True,
    "plans_require_approval": True,
    "follow_up_reminder_min": 30,
    "default_plan_mode": "balanced",  # Phase 6 route preferences, applied to new day plans
    "default_travel_mode": "car",
    "location_retention_days": 180,
    "ai_features": {"why_order": True, "plan_ai": True, "dispatch_reason": True, "fill_ai": True, "follow_up_suggestions": True,
                    "ask_ai": True, "assistant": True, "predictive": True, "customer_insights": True, "ai_summaries": True, "analytics_insights": True},
    # Phase 7 alerts, escalation, assistant and summaries (REQ-327)
    "missed_checkin_min": 30,
    "late_tolerance_min": 10,
    "report_threshold_min": 120,
    "escalation_employee_min": 120,
    "escalation_supervisor_min": 240,
    "unproductive_min_visits": 3,
    "unproductive_idle_min": 90,
    "daily_summary_offset_min": 30,
    "briefing_offset_min": 45,
    "weekly_summary_time": "08:00",
    "email_summaries": True,
    # Phase 8 workforce ops
    "max_break_min": 60,
    "expense_rates": {"two_wheeler": 4, "car": 10},
    "expense_limits": {"Fuel": 1500, "Food": 500, "Lodging": 3000, "Parking/Toll": 300, "Other": 1000},
    "ask_ai_rate_per_hour": 30,
}
SETTINGS_LIMITS = {
    "interval_s": (5, 3600),
    "min_distance_m": (0, 1000),
    "geofence_radius_m": (50, 50000),
    "inactivity_min": (1, 480),
    "low_accuracy_m": (10, 5000),
    "no_signal_extra_min": (0, 120),
    "outside_work_area_min": (1, 240),
    "poor_accuracy_min": (1, 240),
    "missed_visit_grace_min": (0, 1440),
    "follow_up_reminder_min": (1, 1440),
    "location_retention_days": (30, 730),
    "missed_checkin_min": (1, 480),
    "late_tolerance_min": (0, 240),
    "report_threshold_min": (1, 1440),
    "escalation_employee_min": (1, 1440),
    "escalation_supervisor_min": (1, 2880),
    "unproductive_min_visits": (1, 20),
    "unproductive_idle_min": (10, 600),
    "daily_summary_offset_min": (0, 240),
    "briefing_offset_min": (0, 240),
    "max_break_min": (1, 480),  # 1 allowed for tests; the UI suggests 15+
    "ask_ai_rate_per_hour": (1, 1000),
}

EXC = {
    "inactive": ("Inactive", "medium"),
    "no_signal": ("No signal", "medium"),
    "outside_work_area": ("Outside work area", "medium"),
    "gps_mock": ("GPS risk: High — mock location", "high"),
    "gps_jump": ("GPS risk: Medium — impossible jump", "medium"),
    "gps_accuracy": ("GPS risk: Low — poor accuracy", "low"),
    "missed_visit": ("Missed visit", "medium"),
}
RISK_ORDER = {"high": 3, "medium": 2, "low": 1}


def settings_for(company: Company) -> dict:
    return {**SETTINGS_DEFAULTS, **(company.tracking_settings or {})}


def no_signal_window_s(s: dict) -> int:
    return 3 * s["interval_s"] + 60 * s["no_signal_extra_min"]


def low_accuracy_label(acc: Optional[float]) -> str:
    return f"Low accuracy (±{round(acc)} m)"


async def active_consent(user_id: str) -> Optional[dict]:
    return await db.consents.find_one({"user_id": user_id, "status": "active"}, sort=[("agreed_at", -1)])


async def attendance_for(user_id: str, date: str) -> Optional[dict]:
    return await db.attendance.find_one({"user_id": user_id, "date": date})


async def reverse_geocode(lat: float, lng: float) -> str:
    fallback = f"{lat:.5f}, {lng:.5f}"
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        return fallback
    try:
        async with httpx.AsyncClient(timeout=4) as c:
            r = await c.get("https://maps.googleapis.com/maps/api/geocode/json",
                            params={"latlng": f"{lat},{lng}", "key": key})
        results = r.json().get("results") or []
        return results[0]["formatted_address"] if results else fallback
    except Exception:
        return fallback


async def timeline(company_id: str, user_id: str, date: str, at: datetime, type_: str, label: str, **extra) -> None:
    await db.timeline_events.insert_one({"company_id": company_id, "user_id": user_id, "date": date, "at": at,
                                         "type": type_, "label": label, **extra})


# ---------------- Exceptions ----------------
async def raise_exception(company: Company, user: dict, type_: str, at: datetime, label: Optional[str] = None,
                          lat=None, lng=None) -> None:
    base_label, severity = EXC[type_]
    label = label or base_label
    date = geo.local_date(company.timezone, at)
    now = utcnow()
    existing = await db.exceptions.find_one({"user_id": str(user["_id"]), "type": type_, "status": "open", "date": date})
    if existing:
        await db.exceptions.update_one({"_id": existing["_id"]}, {"$set": {"label": label, "updated_at": now}})
        return
    await db.exceptions.insert_one({
        "company_id": company.id, "user_id": str(user["_id"]), "user_name": user["name"], "type": type_,
        "label": label, "severity": severity, "status": "open", "date": date, "started_at": at,
        "lat": lat, "lng": lng, "created_at": now, "updated_at": now,
    })


async def resolve_exception(user_id: str, type_: str) -> None:
    await db.exceptions.update_many({"user_id": user_id, "type": type_, "status": "open"},
                                    {"$set": {"status": "resolved", "resolved_at": utcnow()}})


async def company_geofences(company_id: str) -> list[dict]:
    return await db.geofences.find({"company_id": company_id}).to_list(1000)


def work_areas_for(user: dict, fences: list[dict]) -> list[dict]:
    uid, regions = str(user["_id"]), set(user.get("region_ids", []))
    return [g for g in fences if g["type"] == "work_area"
            and (uid in g.get("assigned_user_ids", []) or regions & set(g.get("region_ids", [])))]


def inside(g: dict, p: dict) -> bool:
    return geo.haversine_m(g["lat"], g["lng"], p["lat"], p["lng"]) <= g["radius_m"]


# ---------------- Ingest ----------------
def _parse_time(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        dt = v
    else:
        try:
            dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except ValueError:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def ingest(company: Company, user: dict, raw_points: list[dict], source: str = "app") -> dict:
    s = settings_for(company)
    uid = str(user["_id"])
    consent = await active_consent(uid)
    now = utcnow()
    att_cache: dict[str, Optional[dict]] = {}
    accepted, rejected, duplicates = [], [], 0
    parsed = []
    for rp in raw_points:
        t = _parse_time(rp.get("recorded_at"))
        parsed.append((t, rp))
    parsed.sort(key=lambda x: x[0] or now)
    for t, rp in parsed:
        cid = str(rp.get("client_point_id") or "")
        reason = None
        lat, lng = rp.get("lat"), rp.get("lng")
        if not cid or t is None or not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) \
                or not (-90 <= lat <= 90 and -180 <= lng <= 180):
            reason = "invalid"
        elif not consent:
            reason = "consent_required"
        elif t > now + timedelta(minutes=2):
            reason = "future_timestamp"
        else:
            date = geo.local_date(company.timezone, t)
            if date not in att_cache:
                att_cache[date] = await attendance_for(uid, date)
            att = att_cache[date]
            tol = timedelta(minutes=2)
            if not att or att["check_in"]["at"] - tol > t or (att.get("check_out") and att["check_out"]["at"] + tol < t):
                reason = "not_checked_in"
            elif not geo.in_working_hours(s, company.timezone, t):
                reason = "outside_working_hours"
            elif consent["agreed_at"] - tol > t:
                reason = "consent_required"
        if reason:
            rejected.append({"client_point_id": cid, "reason": reason})
            continue
        doc = {
            "company_id": company.id, "user_id": uid, "client_point_id": cid,
            "point": {"type": "Point", "coordinates": [float(lng), float(lat)]},
            "lat": float(lat), "lng": float(lng),
            "accuracy": rp.get("accuracy"), "speed": rp.get("speed"), "heading": rp.get("heading"),
            "battery": rp.get("battery"), "is_mock": bool(rp.get("is_mock")),
            "recorded_at": t, "received_at": now, "date": geo.local_date(company.timezone, t),
            "source": rp.get("source") or source, "is_sample": False, "risk": [],
        }
        try:
            res = await db.location_points.insert_one(doc)
            doc["_id"] = res.inserted_id
            accepted.append(doc)
        except DuplicateKeyError:
            duplicates += 1
    if accepted:
        await process_points(company, user, accepted, s)
        marker = await marker_for(company, user, s)
        await hub.publish(company.id, uid, user.get("region_ids", []), {"type": "position", "marker": marker})
    return {"accepted": len(accepted), "duplicates": duplicates, "rejected": rejected}


async def process_points(company: Company, user: dict, points: list[dict], s: dict) -> None:
    uid = str(user["_id"])
    state = await db.tracking_state.find_one({"user_id": uid}) or {"user_id": uid, "company_id": company.id}
    fences = await company_geofences(company.id)
    areas = work_areas_for(user, fences)
    for p in points:
        last = state.get("last_point")
        if last and p["recorded_at"] <= last["recorded_at"]:
            continue  # late (older) offline point: stored, but doesn't move live state
        risk = []
        if p["is_mock"]:
            risk.append("mock")
            await raise_exception(company, user, "gps_mock", p["recorded_at"], lat=p["lat"], lng=p["lng"])
        if last:
            dt = (p["recorded_at"] - last["recorded_at"]).total_seconds()
            dist = geo.d(last, p)
            # Require a real displacement (not GPS noise over a sub-second gap) before calling it a jump.
            noise = 2 * ((last.get("accuracy") or 0) + (p.get("accuracy") or 0))
            if dt >= 1 and dist > max(1000.0, noise) and dist / dt > geo.IMPOSSIBLE_SPEED_MPS:
                risk.append("impossible_jump")
                await raise_exception(company, user, "gps_jump", p["recorded_at"], lat=p["lat"], lng=p["lng"])
            if dist >= max(s["min_distance_m"], geo.JITTER_M) or (p.get("speed") or 0) >= 1.0:
                state["last_moved_at"] = p["recorded_at"]
        else:
            state["last_moved_at"] = p["recorded_at"]
        low = p.get("accuracy") is not None and p["accuracy"] > s["low_accuracy_m"]
        if low:
            risk.append("low_accuracy")
            state["low_acc_since"] = state.get("low_acc_since") or p["recorded_at"]
            if (p["recorded_at"] - state["low_acc_since"]).total_seconds() >= s["poor_accuracy_min"] * 60:
                await raise_exception(company, user, "gps_accuracy", p["recorded_at"], lat=p["lat"], lng=p["lng"])
        else:
            state["low_acc_since"] = None
            anchor = state.get("anchor")
            if not anchor or geo.d(anchor, p) >= geo.STOP_RADIUS_M:
                state["anchor"] = {"lat": p["lat"], "lng": p["lng"], "since": p["recorded_at"]}
                await resolve_exception(uid, "inactive")
            now_inside = {str(g["_id"]) for g in fences if inside(g, p)}
            before = set(state.get("inside_ids", []))
            names = {str(g["_id"]): g["name"] for g in fences}
            for gid in now_inside - before:
                await timeline(company.id, uid, p["date"], p["recorded_at"], "geofence_enter", f"Entered {names[gid]}", geofence_id=gid)
            for gid in before - now_inside:
                if gid in names:
                    await timeline(company.id, uid, p["date"], p["recorded_at"], "geofence_exit", f"Left {names[gid]}", geofence_id=gid)
            state["inside_ids"] = sorted(now_inside)
            if areas:
                if any(inside(g, p) for g in areas):
                    state["outside_since"] = None
                    await resolve_exception(uid, "outside_work_area")
                else:
                    state["outside_since"] = state.get("outside_since") or p["recorded_at"]
        if risk:
            await db.location_points.update_one({"_id": p["_id"]}, {"$set": {"risk": risk}})
        state["last_point"] = {k: p.get(k) for k in ("lat", "lng", "accuracy", "battery", "speed", "recorded_at", "is_mock")}
        await resolve_exception(uid, "no_signal")
    state.pop("_id", None)
    await db.tracking_state.update_one({"user_id": uid}, {"$set": state}, upsert=True)
    await evaluate_user(company, user, s, state, utcnow())


async def evaluate_user(company: Company, user: dict, s: dict, state: Optional[dict], now: datetime) -> None:
    uid = str(user["_id"])
    att = await attendance_for(uid, geo.local_date(company.timezone, now))
    if not att or att.get("check_out") or not state or not geo.in_working_hours(s, company.timezone, now):
        return
    last = state.get("last_point")
    if last and (now - last["recorded_at"]).total_seconds() > no_signal_window_s(s):
        await raise_exception(company, user, "no_signal", last["recorded_at"],
                              label=f"No signal since {geo.hhmm(company.timezone, last['recorded_at'])}",
                              lat=last["lat"], lng=last["lng"])
    anchor = state.get("anchor")
    on_break = bool((att.get("breaks") or [{}])[-1].get("start") and not att["breaks"][-1].get("end"))
    if anchor and not on_break:  # REQ-350: no inactivity alerts during a break
        mins = (now - anchor["since"]).total_seconds() / 60
        if mins >= s["inactivity_min"]:
            fences = await company_geofences(company.id)
            sheltered = any(g["type"] in ("office", "site") and inside(g, anchor) for g in fences)
            if not sheltered:
                await raise_exception(company, user, "inactive", anchor["since"], label=f"Inactive for {int(mins)} min",
                                      lat=anchor["lat"], lng=anchor["lng"])
    since = state.get("outside_since")
    if since and (now - since).total_seconds() >= s["outside_work_area_min"] * 60 and last:
        await raise_exception(company, user, "outside_work_area", since, lat=last["lat"], lng=last["lng"])


async def evaluate_all() -> None:
    now = utcnow()
    async for company_doc in db.companies.find({}):
        company = Company.from_mongo(company_doc)
        s = settings_for(company)
        date = geo.local_date(company.timezone, now)
        async for att in db.attendance.find({"company_id": company.id, "date": date, "check_out": None}):
            user = await db.users.find_one({"_id": to_oid(att["user_id"])})
            state = await db.tracking_state.find_one({"user_id": att["user_id"]})
            if user and user.get("status") == "active":
                await evaluate_user(company, user, s, state, now)


# ---------------- Read models ----------------
async def day_points(user_id: str, tz: str, date: str, include_sample: bool = True) -> list[dict]:
    start, end = geo.day_bounds(tz, date)
    flt: dict = {"user_id": user_id, "recorded_at": {"$gte": start, "$lt": end}}
    if not include_sample:
        flt["is_sample"] = {"$ne": True}
    return await db.location_points.find(flt, {"point": 0}).sort("recorded_at", 1).to_list(5000)


def summarize(points: list[dict], s: dict) -> dict:
    acc = geo.accepted_points(points, s["low_accuracy_m"])
    stops = geo.detect_stops(acc)
    return {
        "distance_km": round(geo.distance_m(acc) / 1000, 2),
        "first_at": points[0]["recorded_at"] if points else None,
        "last_at": points[-1]["recorded_at"] if points else None,
        "stops": stops,
        "point_count": len(points),
        "excluded_low_accuracy": len(points) - len(acc),
    }


def status_of(att: Optional[dict], state: Optional[dict], s: dict, now: datetime, tz: str) -> tuple[str, str]:
    if not att:
        return "not_checked_in", "Not checked in"
    if att.get("check_out"):
        return "checked_out", "Checked out"
    last = (state or {}).get("last_point")
    if not last or (now - last["recorded_at"]).total_seconds() > no_signal_window_s(s):
        since = last["recorded_at"] if last else att["check_in"]["at"]
        return "no_signal", f"No signal since {geo.hhmm(tz, since)}"
    moved = (state or {}).get("last_moved_at")
    if moved and (now - moved).total_seconds() <= max(3 * s["interval_s"], 180):
        return "moving", "Moving"
    return "idle", "Idle"


async def marker_for(company: Company, user: dict, s: dict, att: Optional[dict] = None) -> dict:
    uid = str(user["_id"])
    now = utcnow()
    date = geo.local_date(company.timezone, now)
    att = att or await attendance_for(uid, date)
    state = await db.tracking_state.find_one({"user_id": uid})
    status, label = status_of(att, state, s, now, company.timezone)
    pts = await day_points(uid, company.timezone, date, include_sample=False)
    summary = summarize(pts, s)
    last = pts[-1] if pts else None
    risks = await db.exceptions.find({"user_id": uid, "date": date, "type": {"$in": ["gps_mock", "gps_jump", "gps_accuracy"]}}).to_list(10)
    risks.sort(key=lambda r: -RISK_ORDER[r["severity"]])
    return {
        "user": {"id": uid, "name": user["name"], "employee_code": user.get("employee_code"), "region_ids": user.get("region_ids", [])},
        "status": status,
        "status_label": label,
        "last_point": {
            "lat": last["lat"], "lng": last["lng"], "accuracy": last.get("accuracy"), "battery": last.get("battery"),
            "recorded_at": last["recorded_at"].isoformat(), "time": geo.hhmm(company.timezone, last["recorded_at"]),
        } if last else None,
        "checked_in_at": geo.hhmm(company.timezone, att["check_in"]["at"]) if att else None,
        "checked_out_at": geo.hhmm(company.timezone, att["check_out"]["at"]) if att and att.get("check_out") else None,
        "distance_km": summary["distance_km"],
        "risk": [r["label"] for r in risks],
    }


def working_minutes(att: dict, now: datetime) -> int:
    end = att["check_out"]["at"] if att.get("check_out") else now
    brk = sum(int(((b.get("end") or end) - b["start"]).total_seconds() // 60) for b in att.get("breaks") or [])  # REQ-352
    return max(0, int((end - att["check_in"]["at"]).total_seconds() // 60) - brk)


def hours_label(mins: int) -> str:
    return f"{mins // 60}h {mins % 60:02d}m"
