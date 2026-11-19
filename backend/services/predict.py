"""AI predictive alerts (REQ-315..319). Live-traffic ETAs from the latest real position.

Without the Google key (or a fresh real position) nothing is raised: "Prediction unavailable".
Cost cap (Q-54): at most CAP_PER_HOUR Routes calls per employee per hour; the 15-min matrix cache is reused.
"""
import logging
from datetime import timedelta

from core.db import db
from core.models import FE, Company, utcnow
from services import alerts, geo, notify, routing, webscope
from services import tracking as tr

log = logging.getLogger("predict")
UNAVAILABLE = "Prediction unavailable"
CAP_PER_HOUR = 6          # Plan 6, Must ≤ 12
EVERY_MIN = 10
MOVE_M = 500
FRESH_MIN = 15


class FakeRoutes:
    """Test-only matrix (POST /api/admin/test/fake-routes): straight line at `kmh`, per company, stored in `test_modes`."""

    def __init__(self, kmh: float):
        self.kmh = kmh

    async def matrix(self, points, travel_mode, depart_at):
        dist = [[geo.haversine_m(a[0], a[1], b[0], b[1]) for b in points] for a in points]
        return [[d / (self.kmh / 3.6) for d in row] for row in dist], dist


async def fake_for(company_id: str):
    m = await db.test_modes.find_one({"_id": company_id})
    return FakeRoutes(m["fake_kmh"]) if m and m.get("fake_kmh") else None


async def has_routes(company_id: str = "") -> bool:
    if await fake_for(company_id):
        return True
    try:
        routing.provider()
        return True
    except routing.RouteUnavailable:
        return False


async def latest_real_point(uid: str):
    p = await db.location_points.find_one({"user_id": uid, "is_sample": {"$ne": True}, "is_mock": {"$ne": True}}, sort=[("recorded_at", -1)])
    if not p or p["recorded_at"] < utcnow() - timedelta(minutes=FRESH_MIN):
        return None
    return p


async def calls_last_hour(uid: str) -> int:
    return await db.route_calls.count_documents({"user_id": uid, "at": {"$gte": utcnow() - timedelta(hours=1)}})


async def predict_employee(company: Company, user: dict, force: bool = False) -> dict:
    uid = str(user["_id"])
    tz = company.timezone
    now = utcnow()
    today = geo.local_date(tz, now)
    if not await has_routes(company.id):
        return {"available": False, "message": UNAVAILABLE, "reason": "no_key"}
    p = await latest_real_point(uid)
    if not p:
        return {"available": False, "message": UNAVAILABLE, "reason": "no_position"}
    state = await db.predict_state.find_one({"_id": uid}) or {}
    moved = state.get("lat") is not None and geo.haversine_m(state["lat"], state["lng"], p["lat"], p["lng"]) > MOVE_M
    due = not state.get("at") or state["at"] <= now - timedelta(minutes=EVERY_MIN)
    if not (force or due or moved):
        return await snapshot(uid, today)
    if await calls_last_hour(uid) >= CAP_PER_HOUR:
        return await snapshot(uid, today)
    stops = await db.meetings.find({"employee_id": uid, "date": today, "status": "planned"}).sort("start_at", 1).to_list(50)
    if not stops:
        return {"available": True, "stops": [], "message": None}
    s = tr.settings_for(company)
    pts = [(p["lat"], p["lng"])] + [(m["lat"], m["lng"]) for m in stops]
    try:
        fake = await fake_for(company.id)
        if fake:
            dur, _ = await fake.matrix(pts, "car", now)
        else:
            before = routing.CALLS["matrix"]
            dur, _ = await routing.matrix(pts, "car", now)
            if routing.CALLS["matrix"] != before:  # cache hits cost nothing
                await db.route_calls.insert_one({"user_id": uid, "at": now})
    except routing.RouteUnavailable:
        return {"available": False, "message": UNAVAILABLE, "reason": "route_error"}
    await db.predict_state.replace_one({"_id": uid}, {"_id": uid, "at": now, "lat": p["lat"], "lng": p["lng"]}, upsert=True)
    t, prev, out = now, 0, []
    day0, _ = geo.day_bounds(tz, today)
    eh = geo.parse_hhmm(s["end"])
    work_end = day0 + timedelta(hours=eh.hour, minutes=eh.minute)
    for i, m in enumerate(stops, start=1):
        t = t + timedelta(seconds=dur[prev][i])
        eta = max(t, m["start_at"]) if m["timing"] == "fixed" else t
        late = int((t - m["start_at"]).total_seconds() // 60)
        out.append({"meeting_id": str(m["_id"]), "customer": m["customer_name"], "timing": m["timing"], "start_time": m["start_time"],
                    "eta": geo.hhmm(tz, t), "late_min": max(0, late), "fits_day": eta + timedelta(minutes=m["duration_min"]) <= work_end})
        t = eta + timedelta(minutes=m["duration_min"])
        prev = i
    await db.predictions.replace_one({"_id": f"{uid}:{today}"}, {"_id": f"{uid}:{today}", "user_id": uid, "date": today, "stops": out, "at": now}, upsert=True)
    await raise_predictive(company, user, today, stops, out, s)
    return await snapshot(uid, today)


async def raise_predictive(company: Company, user: dict, today: str, stops: list[dict], out: list[dict], s: dict) -> None:
    tol = s["late_tolerance_min"]
    by_id = {str(m["_id"]): m for m in stops}
    for o in out:
        m = by_id[o["meeting_id"]]
        if m["timing"] != "fixed" or o["late_min"] <= tol or m["start_at"] <= utcnow():
            continue
        key = f"pl:{o['meeting_id']}"
        label = f"Likely late for {o['customer']} by ~{o['late_min']} min"
        doc = await alerts.raise_alert(company, user, "likely_late", label, key, {"type": "meeting", "id": o["meeting_id"]})
        if doc:
            await db.exceptions.update_one({"_id": doc["_id"]}, {"$set": {"predicted_late_min": o["late_min"]}})
            continue
        e = await db.exceptions.find_one({"alert_key": key})
        if e and e["status"] != "resolved" and o["late_min"] > (e.get("predicted_late_min") or 0) + 10:  # REQ-319
            await db.exceptions.update_one({"_id": e["_id"]}, {"$set": {"label": label, "predicted_late_min": o["late_min"], "updated_at": utcnow()}})
            link = {"type": "alert", "id": str(e["_id"])}
            await notify.send(company.id, str(user["_id"]), "predictive", label, "ETA got worse", link=link, tz=company.timezone,
                              dedupe=f"{key}:{o['late_min'] // 10}")
            for sup in await alerts.managers_of(user):
                await notify.send(company.id, str(sup["_id"]), "predictive", f"{label} — {user['name']}", "", link=link, tz=company.timezone,
                                  dedupe=f"{key}:{o['late_min'] // 10}:sup")
    miss = [o for o in out if not o["fits_day"]]
    if miss:
        names = ", ".join(o["customer"] for o in miss)
        await alerts.raise_alert(company, user, "likely_miss", f"Likely to miss {len(miss)} visits today: {names}", f"pm:{user['_id']}:{today}",
                                 {"type": "plan", "id": str(user["_id"]), "date": today})


async def snapshot(uid: str, today: str) -> dict:
    p = await db.predictions.find_one({"_id": f"{uid}:{today}"})
    return {"available": True, "message": None, "stops": (p or {}).get("stops", []), "computed_at": p["at"].isoformat() if p else None}


async def run_company(company: Company) -> int:
    if not webscope.ai_enabled(company, "predictive") or not await has_routes(company.id):
        return 0
    n = 0
    today = geo.local_date(company.timezone, utcnow())
    checked = [a["user_id"] async for a in db.attendance.find({"company_id": company.id, "date": today, "status": "checked_in",
                                                                "is_sample": {"$ne": True}}, {"user_id": 1})]
    async for u in db.users.find({"company_id": company.id, "role": FE, "status": "active"}):
        if str(u["_id"]) in checked:
            await predict_employee(company, u)
            n += 1
    return n


async def run_all() -> None:
    async for c in db.companies.find({}):
        await run_company(Company.from_mongo(c))
