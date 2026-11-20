import os
from datetime import date as date_cls, datetime
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, ctx_from_token, get_ctx, get_scoped, require_roles, scoped, to_oid
from core.models import ADMIN, FE, RM, SA, utcnow
from core.realtime import Conn, hub
from services import audit, geo
from services import tracking as tr
from services.people import bad
from services.visibility import can_see, ensure_visible, scope_filter

router = APIRouter(tags=["tracking"])
MAPS_MISSING = "Address search unavailable: Google Maps key not configured"


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def managers_only(ctx: Ctx) -> None:
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Only managers can view team locations")


# ---------------- Settings ----------------
class SettingsIn(BaseModel):
    working_days: Optional[list[int]] = None
    start: Optional[str] = None
    end: Optional[str] = None
    interval_s: Optional[int] = None
    min_distance_m: Optional[int] = None
    geofence_radius_m: Optional[int] = None
    inactivity_min: Optional[int] = None
    low_accuracy_m: Optional[int] = None
    no_signal_extra_min: Optional[int] = None
    outside_work_area_min: Optional[int] = None
    poor_accuracy_min: Optional[int] = None
    missed_visit_grace_min: Optional[int] = None
    auto_carry_forward: Optional[bool] = None
    plans_require_approval: Optional[bool] = None
    follow_up_reminder_min: Optional[int] = None
    default_plan_mode: Optional[str] = None
    default_travel_mode: Optional[str] = None
    location_retention_days: Optional[int] = None
    ai_features: Optional[dict[str, bool]] = None
    missed_checkin_min: Optional[int] = None
    late_tolerance_min: Optional[int] = None
    report_threshold_min: Optional[int] = None
    escalation_employee_min: Optional[int] = None
    escalation_supervisor_min: Optional[int] = None
    unproductive_min_visits: Optional[int] = None
    unproductive_idle_min: Optional[int] = None
    daily_summary_offset_min: Optional[int] = None
    briefing_offset_min: Optional[int] = None
    weekly_summary_time: Optional[str] = None
    email_summaries: Optional[bool] = None
    max_break_min: Optional[int] = None
    ask_ai_rate_per_hour: Optional[int] = None
    expense_rates: Optional[dict[str, float]] = None
    expense_limits: Optional[dict[str, Optional[float]]] = None


@router.get("/tracking/settings")
async def get_settings(ctx: Ctx = Depends(get_ctx)):
    return {**tr.settings_for(ctx.company), "timezone": ctx.company.timezone, "defaults": tr.SETTINGS_DEFAULTS}


@router.put("/tracking/settings")
async def put_settings(body: SettingsIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    current = tr.settings_for(ctx.company)
    upd = body.model_dump(exclude_none=True)
    if "working_days" in upd:
        days = sorted(set(upd["working_days"]))
        if not days or any(d < 0 or d > 6 for d in days):
            raise bad("Choose at least one working day")
        upd["working_days"] = days
    for k in ("start", "end", "weekly_summary_time"):
        if k in upd:
            try:
                geo.parse_hhmm(upd[k])
            except Exception:
                raise bad("Use HH:MM for working hours")
    if geo.parse_hhmm(upd.get("start", current["start"])) >= geo.parse_hhmm(upd.get("end", current["end"])):
        raise bad("Working hours must end after they start")
    for k, (lo, hi) in tr.SETTINGS_LIMITS.items():
        if k in upd and not lo <= upd[k] <= hi:
            raise bad(f"{k.replace('_', ' ')} must be between {lo} and {hi}")
    if ({"ai_features", "location_retention_days"} & upd.keys()) and ctx.role != SA:
        raise HTTPException(status_code=403, detail="Only a Super Admin can change AI features and location retention")
    if upd.get("default_plan_mode") not in (None, "shortest", "fastest", "balanced"):
        raise bad("Default optimisation mode must be shortest, fastest or balanced")
    if upd.get("default_travel_mode") not in (None, "car", "two_wheeler"):
        raise bad("Default travel mode must be car or two_wheeler")
    if "ai_features" in upd:
        from services.webscope import AI_FEATURES
        unknown = set(upd["ai_features"]) - set(AI_FEATURES)
        if unknown:
            raise bad(f"Unknown AI feature: {', '.join(sorted(unknown))}")
        upd["ai_features"] = {**{k: True for k in AI_FEATURES}, **(current.get("ai_features") or {}), **upd["ai_features"]}
    if "expense_rates" in upd:  # Phase 8: rate changes only affect new claims (rate is snapshotted on each claim)
        if set(upd["expense_rates"]) - {"two_wheeler", "car"} or any(v is None or not 0 < v <= 100 for v in upd["expense_rates"].values()):
            raise bad("Rates must be for two_wheeler or car, between ₹0 and ₹100 per km")
        upd["expense_rates"] = {**(current.get("expense_rates") or tr.SETTINGS_DEFAULTS["expense_rates"]), **upd["expense_rates"]}
    if "expense_limits" in upd:
        if any(v is not None and v < 0 for v in upd["expense_limits"].values()):
            raise bad("Policy limits can't be negative")
        upd["expense_limits"] = {**(current.get("expense_limits") or tr.SETTINGS_DEFAULTS["expense_limits"]), **upd["expense_limits"]}
    new = {**current, **upd}
    await db.companies.update_one({"_id": to_oid(ctx.company_id)}, {"$set": {"tracking_settings": new}})
    changed = {k: v for k, v in upd.items() if current.get(k) != v}
    if changed:
        await audit.record(ctx.company_id, audit.TRACKING_SETTINGS_UPDATED, actor=ctx.actor(),
                           target={"type": "settings", "id": "tracking", "name": "Tracking settings"},
                           before={k: current.get(k) for k in changed}, after=changed)
    return {**new, "timezone": ctx.company.timezone, "defaults": tr.SETTINGS_DEFAULTS}


# ---------------- Consent ----------------
class ConsentIn(BaseModel):
    version: str = tr.CONSENT_VERSION


def consent_out(c: Optional[dict]) -> Optional[dict]:
    return {"version": c["version"], "agreed_at": iso(c["agreed_at"]), "status": c["status"]} if c else None


@router.get("/consent/me")
async def my_consent(ctx: Ctx = Depends(get_ctx)):
    return {"consent": consent_out(await tr.active_consent(ctx.user_id)), "current_version": tr.CONSENT_VERSION}


@router.post("/consent")
async def give_consent(body: ConsentIn, ctx: Ctx = Depends(get_ctx)):
    existing = await tr.active_consent(ctx.user_id)
    if existing:
        return {"consent": consent_out(existing)}
    doc = {"company_id": ctx.company_id, "user_id": ctx.user_id, "version": body.version, "status": "active",
           "agreed_at": utcnow(), "withdrawn_at": None}
    await db.consents.insert_one(doc)
    await audit.record(ctx.company_id, audit.CONSENT_GIVEN, actor=ctx.actor(), target=audit.user_ref(ctx.user),
                       after={"version": body.version})
    return {"consent": consent_out(doc)}


@router.post("/consent/withdraw")
async def withdraw_consent(ctx: Ctx = Depends(get_ctx)):
    now = utcnow()
    res = await db.consents.update_many({"user_id": ctx.user_id, "status": "active"},
                                        {"$set": {"status": "withdrawn", "withdrawn_at": now}})
    date = geo.local_date(ctx.company.timezone, now)
    att = await tr.attendance_for(ctx.user_id, date)
    if att and not att.get("check_out"):  # tracking stops immediately: close the day
        await db.attendance.update_one({"_id": att["_id"]}, {"$set": {
            "check_out": {"at": now, "lat": None, "lng": None, "accuracy": None, "place": "Consent withdrawn", "reason": "consent_withdrawn"},
            "status": "checked_out"}})
        await tr.timeline(ctx.company_id, ctx.user_id, date, now, "check_out", "Checked out (consent withdrawn)")
    if res.modified_count:
        await audit.record(ctx.company_id, audit.CONSENT_WITHDRAWN, actor=ctx.actor(), target=audit.user_ref(ctx.user),
                           before={"status": "active"}, after={"status": "withdrawn"})
    return {"consent": None}


# ---------------- Attendance ----------------
class FixIn(BaseModel):
    lat: Optional[float] = None
    lng: Optional[float] = None
    accuracy: Optional[float] = None
    is_mock: bool = False
    battery: Optional[float] = None
    speed: Optional[float] = None


def attendance_out(att: Optional[dict], tz: str) -> Optional[dict]:
    if not att:
        return None
    now = utcnow()

    def fix(f):
        if not f:
            return None
        return {"at": iso(f["at"]), "time": geo.hhmm(tz, f["at"]), "lat": f.get("lat"), "lng": f.get("lng"),
                "accuracy": f.get("accuracy"), "place": f.get("place"),
                "low_accuracy_label": f.get("low_accuracy_label"), "reason": f.get("reason")}

    mins = tr.working_minutes(att, now)
    return {"id": str(att["_id"]), "date": att["date"], "status": "checked_out" if att.get("check_out") else "checked_in",
            "check_in": fix(att["check_in"]), "check_out": fix(att.get("check_out")), "working_minutes": mins,
            "working_hours_label": tr.hours_label(mins), "is_sample": att.get("is_sample", False)}


async def me_payload(ctx: Ctx) -> dict:
    s = tr.settings_for(ctx.company)
    now = utcnow()
    att = await tr.attendance_for(ctx.user_id, geo.local_date(ctx.company.timezone, now))
    consent = await tr.active_consent(ctx.user_id)
    in_hours = geo.in_working_hours(s, ctx.company.timezone, now)
    checked_in = bool(att and not att.get("check_out"))
    pts = await tr.day_points(ctx.user_id, ctx.company.timezone, geo.local_date(ctx.company.timezone, now), include_sample=False)
    return {
        "attendance": attendance_out(att, ctx.company.timezone),
        "consent": consent_out(consent),
        "in_working_hours": in_hours,
        "tracking_active": bool(consent and checked_in and in_hours),
        "message": None if consent else "Location consent is needed to start your day",
        "paused_message": "Tracking paused: outside working hours" if checked_in and not in_hours else None,
        "distance_km": tr.summarize(pts, s)["distance_km"],
        "settings": {k: s[k] for k in ("interval_s", "min_distance_m", "low_accuracy_m", "working_days", "start", "end")},
        "timezone": ctx.company.timezone,
    }


@router.get("/attendance/me")
async def attendance_me(ctx: Ctx = Depends(get_ctx)):
    return await me_payload(ctx)


@router.post("/attendance/check-in")
async def check_in(body: FixIn, ctx: Ctx = Depends(get_ctx)):
    if not await tr.active_consent(ctx.user_id):
        raise bad("Location consent is needed to start your day", 403)
    now = utcnow()
    date = geo.local_date(ctx.company.timezone, now)
    existing = await tr.attendance_for(ctx.user_id, date)
    if existing and (existing.get("check_out") or {}).get("reason") == "consent_withdrawn" \
            and not geo.in_working_hours(tr.settings_for(ctx.company), ctx.company.timezone, now):
        raise bad("Tracking paused: outside working hours")
    if existing and (existing.get("check_out") or {}).get("reason") == "consent_withdrawn" \
            and geo.in_working_hours(tr.settings_for(ctx.company), ctx.company.timezone, now):
        # consent re-given after a withdrawal: resume the same day's record (still one check-in per day)
        await db.attendance.update_one({"_id": existing["_id"]}, {"$set": {"check_out": None, "status": "checked_in"}})
        await tr.timeline(ctx.company_id, ctx.user_id, date, now, "check_in", f"Resumed at {geo.hhmm(ctx.company.timezone, now)}")
        return {**await me_payload(ctx), "already_checked_in": True}
    if existing:
        payload = await me_payload(ctx)
        return {**payload, "already_checked_in": True}
    if body.lat is None or body.lng is None:
        raise bad("Location is off. Turn it on to check in.")
    s = tr.settings_for(ctx.company)
    if not geo.in_working_hours(s, ctx.company.timezone, now):
        raise bad("Tracking paused: outside working hours")
    low = body.accuracy is not None and body.accuracy > s["low_accuracy_m"]
    fix = {"at": now, "lat": body.lat, "lng": body.lng, "accuracy": body.accuracy,
           "place": await tr.reverse_geocode(body.lat, body.lng),
           "low_accuracy_label": tr.low_accuracy_label(body.accuracy) if low else None}
    try:
        res = await db.attendance.insert_one({"company_id": ctx.company_id, "user_id": ctx.user_id, "date": date,
                                              "check_in": fix, "check_out": None, "status": "checked_in",
                                              "is_sample": False, "created_at": now})
    except Exception:
        return {**await me_payload(ctx), "already_checked_in": True}
    await tr.timeline(ctx.company_id, ctx.user_id, date, now, "check_in", f"Checked in at {geo.hhmm(ctx.company.timezone, now)}")
    await audit.record(ctx.company_id, audit.CHECK_IN, actor=ctx.actor(), target=audit.user_ref(ctx.user),
                       meta={"attendance_id": str(res.inserted_id), "accuracy": body.accuracy})
    await tr.ingest(ctx.company, await db.users.find_one({"_id": to_oid(ctx.user_id)}), [{
        "client_point_id": f"checkin-{res.inserted_id}", "lat": body.lat, "lng": body.lng, "accuracy": body.accuracy,
        "is_mock": body.is_mock, "battery": body.battery, "speed": body.speed, "recorded_at": now, "source": "check_in"}])
    from services import alerts
    await alerts.on_check_in(ctx.company, ctx.user_id)
    return {**await me_payload(ctx), "already_checked_in": False}


@router.post("/attendance/check-out")
async def check_out(body: FixIn, ctx: Ctx = Depends(get_ctx)):
    now = utcnow()
    date = geo.local_date(ctx.company.timezone, now)
    att = await tr.attendance_for(ctx.user_id, date)
    if not att:
        raise bad("You haven't checked in today")
    if att.get("check_out"):
        return await me_payload(ctx)
    user = await db.users.find_one({"_id": to_oid(ctx.user_id)})
    if body.lat is not None and body.lng is not None:
        await tr.ingest(ctx.company, user, [{
            "client_point_id": f"checkout-{att['_id']}", "lat": body.lat, "lng": body.lng, "accuracy": body.accuracy,
            "is_mock": body.is_mock, "battery": body.battery, "recorded_at": now, "source": "check_out"}])
    place = await tr.reverse_geocode(body.lat, body.lng) if body.lat is not None and body.lng is not None else None
    await db.attendance.update_one({"_id": att["_id"]}, {"$set": {"status": "checked_out", "check_out": {
        "at": now, "lat": body.lat, "lng": body.lng, "accuracy": body.accuracy, "place": place}}})
    await tr.timeline(ctx.company_id, ctx.user_id, date, now, "check_out", f"Checked out at {geo.hhmm(ctx.company.timezone, now)}")
    await audit.record(ctx.company_id, audit.CHECK_OUT, actor=ctx.actor(), target=audit.user_ref(ctx.user))
    await tr.resolve_exception(ctx.user_id, "no_signal")
    await tr.resolve_exception(ctx.user_id, "inactive")
    await hub.publish(ctx.company_id, ctx.user_id, user.get("region_ids", []),
                      {"type": "position", "marker": await tr.marker_for(ctx.company, user, tr.settings_for(ctx.company))})
    return await me_payload(ctx)


async def scoped_employees(ctx: Ctx, q: Optional[str] = None) -> list[dict]:
    flt = await scope_filter(ctx)
    docs = await db.users.find({"$and": [flt, {"role": FE, "status": "active"}]}).sort("name", 1).to_list(5000)
    if q:
        docs = [d for d in docs if q.lower() in d["name"].lower()]
    return docs


@router.get("/attendance/today")
async def attendance_today(date: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    managers_only(ctx)
    date = date or geo.local_date(ctx.company.timezone, utcnow())
    users = await scoped_employees(ctx)
    atts = {a["user_id"]: a async for a in db.attendance.find({"company_id": ctx.company_id, "date": date,
                                                              "user_id": {"$in": [str(u["_id"]) for u in users]}})}
    items = []
    for u in users:
        a = atts.get(str(u["_id"]))
        out = attendance_out(a, ctx.company.timezone)
        status = out["status"] if out else "not_checked_in"
        items.append({"user": {"id": str(u["_id"]), "name": u["name"], "employee_code": u.get("employee_code")},
                      "status": status,
                      "status_label": {"not_checked_in": "Not checked in", "checked_in": "Checked in",
                                       "checked_out": "Checked out"}[status],
                      "attendance": out})
    counts = {k: sum(1 for i in items if i["status"] == k) for k in ("checked_in", "checked_out", "not_checked_in")}
    return {"date": date, "items": items, "counts": counts}


# ---------------- Points ----------------
class PointIn(BaseModel):
    client_point_id: str
    lat: float
    lng: float
    recorded_at: str
    accuracy: Optional[float] = None
    speed: Optional[float] = None
    heading: Optional[float] = None
    battery: Optional[float] = None
    is_mock: bool = False
    source: Optional[str] = None


class PointsIn(BaseModel):
    points: list[PointIn]


@router.post("/tracking/points")
async def post_points(body: PointsIn, ctx: Ctx = Depends(get_ctx)):
    if len(body.points) > 500:
        raise bad("Send at most 500 points per batch")
    user = await db.users.find_one({"_id": to_oid(ctx.user_id)})
    return await tr.ingest(ctx.company, user, [p.model_dump() for p in body.points])


# ---------------- Live map ----------------
@router.get("/tracking/live")
async def live(q: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    managers_only(ctx)
    s = tr.settings_for(ctx.company)
    date = geo.local_date(ctx.company.timezone, utcnow())
    users = await scoped_employees(ctx, q)
    atts = {a["user_id"]: a async for a in db.attendance.find({"company_id": ctx.company_id, "date": date, "is_sample": {"$ne": True}})}
    items = [await tr.marker_for(ctx.company, u, s, atts[str(u["_id"])]) for u in users if str(u["_id"]) in atts]
    return {"items": items, "date": date, "not_checked_in": len(users) - len(items)}


@router.get("/tracking/users/{user_id}/locations")
async def user_locations(user_id: str, date: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    await ensure_visible(ctx, user_id)
    date = date or geo.local_date(ctx.company.timezone, utcnow())
    try:
        date_cls.fromisoformat(date)
    except ValueError:
        raise bad("Use YYYY-MM-DD for the date")
    pts = await tr.day_points(user_id, ctx.company.timezone, date)
    return {"items": [point_out(p, ctx.company.timezone) for p in pts]}


def point_out(p: dict, tz: str) -> dict:
    return {"id": str(p["_id"]), "lat": p["lat"], "lng": p["lng"], "accuracy": p.get("accuracy"), "speed": p.get("speed"),
            "battery": p.get("battery"), "is_mock": p.get("is_mock", False), "risk": p.get("risk", []),
            "recorded_at": iso(p["recorded_at"]), "time": geo.hhmm(tz, p["recorded_at"]),
            "is_sample": p.get("is_sample", False), "source": p.get("source")}


@router.get("/tracking/users/{user_id}/route")
async def route(user_id: str, date: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    user = await ensure_visible(ctx, user_id)
    tz = ctx.company.timezone
    date = date or geo.local_date(tz, utcnow())
    try:
        datetime.fromisoformat(date)
    except ValueError:
        raise bad("Use YYYY-MM-DD for the date")
    s = tr.settings_for(ctx.company)
    pts = await tr.day_points(user_id, tz, date)
    summ = tr.summarize(pts, s)
    events = await db.timeline_events.find({"user_id": user_id, "date": date}).sort("at", 1).to_list(500)
    excs = await db.exceptions.find({"user_id": user_id, "date": date}).sort("created_at", 1).to_list(200)
    att = await tr.attendance_for(user_id, date)
    return {
        "user": {"id": user.id, "name": user.name}, "date": date,
        "is_sample": any(p.get("is_sample") for p in pts),
        "points": [point_out(p, tz) for p in pts],
        "summary": {"distance_km": summ["distance_km"], "first_time": geo.hhmm(tz, summ["first_at"]) if pts else None,
                    "last_time": geo.hhmm(tz, summ["last_at"]) if pts else None, "stops_count": len(summ["stops"]),
                    "point_count": summ["point_count"], "excluded_low_accuracy": summ["excluded_low_accuracy"]},
        "stops": [{"lat": st["lat"], "lng": st["lng"], "arrival": geo.hhmm(tz, st["arrival"]),
                   "departure": geo.hhmm(tz, st["departure"]), "duration_min": st["duration_min"]} for st in summ["stops"]],
        "events": [{"type": e["type"], "label": e["label"], "time": geo.hhmm(tz, e["at"]), "at": iso(e["at"])} for e in events],
        "risk": sorted({e["label"] for e in excs if e["type"].startswith("gps_")}),
        "attendance": attendance_out(att, tz),
        "message": None if pts else "No location data for this day",
    }


# ---------------- Geofences ----------------
class GeofenceIn(BaseModel):
    name: str
    type: str
    lat: float
    lng: float
    radius_m: Optional[float] = None
    address: Optional[str] = None
    region_ids: list[str] = []
    assigned_user_ids: list[str] = []


class GeofenceUpdate(BaseModel):
    name: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    radius_m: Optional[float] = None
    address: Optional[str] = None
    region_ids: Optional[list[str]] = None
    assigned_user_ids: Optional[list[str]] = None


GEOFENCE_TYPES = {"office": "Office", "site": "Site", "work_area": "Work area"}


def geofence_out(g: dict) -> dict:
    return {"id": str(g["_id"]), "name": g["name"], "type": g["type"], "type_label": GEOFENCE_TYPES[g["type"]],
            "lat": g["lat"], "lng": g["lng"], "radius_m": g["radius_m"], "address": g.get("address"),
            "region_ids": g.get("region_ids", []), "assigned_user_ids": g.get("assigned_user_ids", []),
            "is_demo": g.get("is_demo", False)}


def check_radius(r: float) -> None:
    if r < 50 or r > 50000:
        raise bad("Radius must be between 50 m and 50 km")


@router.get("/geofences")
async def list_geofences(ctx: Ctx = Depends(get_ctx)):
    docs = await db.geofences.find(scoped(ctx)).sort("name", 1).to_list(1000)
    return {"items": [geofence_out(g) for g in docs]}


@router.post("/geofences", status_code=201)
async def create_geofence(body: GeofenceIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    name = body.name.strip()
    if not name:
        raise bad("Enter a geofence name")
    if body.type not in GEOFENCE_TYPES:
        raise bad("Type must be Office, Site or Work area")
    radius = body.radius_m if body.radius_m is not None else tr.settings_for(ctx.company)["geofence_radius_m"]
    check_radius(radius)
    if not (-90 <= body.lat <= 90 and -180 <= body.lng <= 180):
        raise bad("Enter a valid latitude and longitude")
    doc = {"company_id": ctx.company_id, "name": name, "type": body.type, "lat": body.lat, "lng": body.lng,
           "center": {"type": "Point", "coordinates": [body.lng, body.lat]}, "radius_m": radius,
           "address": body.address, "region_ids": body.region_ids, "assigned_user_ids": body.assigned_user_ids,
           "created_at": utcnow(), "created_by": ctx.user_id}
    res = await db.geofences.insert_one(doc)
    doc["_id"] = res.inserted_id
    await audit.record(ctx.company_id, audit.GEOFENCE_CREATED, actor=ctx.actor(),
                       target={"type": "geofence", "id": str(res.inserted_id), "name": name},
                       after={"type": body.type, "radius_m": radius, "lat": body.lat, "lng": body.lng})
    return geofence_out(doc)


@router.patch("/geofences/{gid}")
async def update_geofence(gid: str, body: GeofenceUpdate, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    g = await get_scoped(ctx, "geofences", gid, "Geofence not found")
    upd = body.model_dump(exclude_none=True)
    if "radius_m" in upd:
        check_radius(upd["radius_m"])
    if "lat" in upd or "lng" in upd:
        lat, lng = upd.get("lat", g["lat"]), upd.get("lng", g["lng"])
        upd["center"] = {"type": "Point", "coordinates": [lng, lat]}
    if upd:
        await db.geofences.update_one({"_id": g["_id"]}, {"$set": upd})
        await audit.record(ctx.company_id, audit.GEOFENCE_UPDATED, actor=ctx.actor(),
                           target={"type": "geofence", "id": gid, "name": upd.get("name", g["name"])},
                           before={k: g.get(k) for k in upd if k != "center"},
                           after={k: v for k, v in upd.items() if k != "center"})
    return geofence_out(await db.geofences.find_one({"_id": g["_id"]}))


@router.delete("/geofences/{gid}")
async def delete_geofence(gid: str, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    g = await get_scoped(ctx, "geofences", gid, "Geofence not found")
    await db.geofences.delete_one({"_id": g["_id"]})
    await audit.record(ctx.company_id, audit.GEOFENCE_DELETED, actor=ctx.actor(),
                       target={"type": "geofence", "id": gid, "name": g["name"]})
    return {"ok": True}


@router.get("/places/search")
async def places_search(q: str = Query(..., min_length=2), ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        raise HTTPException(status_code=503, detail=MAPS_MISSING)
    try:
        async with httpx.AsyncClient(timeout=8) as c:
            r = await c.post("https://places.googleapis.com/v1/places:searchText",
                             headers={"X-Goog-Api-Key": key,
                                      "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.location"},
                             json={"textQuery": q, "regionCode": "IN"})
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Address search failed. Try again.")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Address search failed: check the Google Maps key (Places API)")
    return {"items": [{"name": p.get("displayName", {}).get("text"), "address": p.get("formattedAddress"),
                       "lat": p["location"]["latitude"], "lng": p["location"]["longitude"]}
                      for p in r.json().get("places", []) if p.get("location")]}


# ---------------- Exceptions ----------------
@router.get("/exceptions")
async def list_exceptions(type: Optional[str] = None, status: Optional[str] = None, limit: int = Query(100, le=300),
                          ctx: Ctx = Depends(get_ctx)):
    managers_only(ctx)
    ids = [str(u["_id"]) for u in await scoped_employees(ctx)]
    flt: dict = {"company_id": ctx.company_id, "user_id": {"$in": ids}}
    if type:
        flt["type"] = type
    if status:
        flt["status"] = status
    docs = await db.exceptions.find(flt).sort("created_at", -1).limit(limit).to_list(limit)
    tz = ctx.company.timezone
    from services.alerts import ALERT_TYPES
    return {"types": [{"key": k, "label": v[0]} for k, v in {**tr.EXC, **ALERT_TYPES}.items()],
            "items": [{"id": str(e["_id"]), "user": {"id": e["user_id"], "name": e["user_name"]}, "type": e["type"],
                       "label": e["label"], "severity": e["severity"], "status": e["status"], "date": e["date"],
                       "time": geo.hhmm(tz, e["started_at"]), "created_time": geo.hhmm(tz, e["created_at"]),
                       "lat": e.get("lat"), "lng": e.get("lng"), "is_alert": bool(e.get("is_alert")),
                       "escalation_level": e.get("escalation_level", 0)} for e in docs]}


# ---------------- WebSocket ----------------
@router.get("/consent/disclosure")
async def consent_disclosure(ctx: Ctx = Depends(get_ctx)):
    """REQ-281: the disclosure states the company's current retention period."""
    days = tr.settings_for(ctx.company)["location_retention_days"]
    return {"retention_days": days,
            "text": f"Location is collected only while you are checked in and within working hours. "
                    f"Location history is kept for {days} days and then deleted automatically."}


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str = ""):
    await ws.accept()
    try:
        ctx = await ctx_from_token(token)
        if ctx.user.must_change_password:
            raise HTTPException(status_code=403)
    except HTTPException:
        await ws.send_json({"type": "error", "code": "unauthorized"})
        await ws.close(code=4401)
        return
    conn = Conn(ws=ws, ctx=ctx)
    hub.add(conn)
    await ws.send_json({"type": "hello", "user_id": ctx.user_id})
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "ping":
                await ws.send_json({"type": "pong"})
                continue
            if msg.get("type") != "subscribe":
                continue
            refused = None
            if msg.get("scope") == "team":
                if ctx.role == FE:
                    refused = "Field employees can't subscribe to team locations"
                else:
                    conn.team = True
            elif msg.get("user_id"):
                uid = str(msg["user_id"])
                ok = await db.users.count_documents({"_id": to_oid(uid), "company_id": ctx.company_id}, limit=1) \
                    and await can_see(ctx, uid)
                if ok:
                    conn.users.add(uid)
                else:
                    refused = "This person is outside your team"
            elif msg.get("region_id"):
                rid = str(msg["region_id"])
                exists = await db.regions.count_documents({"_id": to_oid(rid), "company_id": ctx.company_id}, limit=1)
                if exists and (ctx.role in (SA, ADMIN) or (ctx.role == RM and rid in ctx.user.region_ids)):
                    conn.regions.add(rid)
                else:
                    refused = "This region is outside your scope"
            else:
                refused = "Unknown subscription"
            if refused:
                await ws.send_json({"type": "subscription_refused", "request": msg, "detail": refused})
            else:
                await ws.send_json({"type": "subscribed", "request": msg})
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        hub.remove(conn)
