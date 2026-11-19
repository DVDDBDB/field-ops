"""Phase 2 demo seed: geofences (once) + previous-working-day SAMPLE routes (refreshed daily).

Sample points are marked is_sample=True, live on the previous working day only and are
excluded from the Live map. They are clearly labelled "Sample data" in the app.
"""
import logging
import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from core.db import db
from core.models import utcnow
from services import geo
from services import tracking as tr

SEED_KEY = "acme-demo"
GEOFENCES = [
    ("Acme North Office – Connaught Place", "office", 28.6315, 77.2167, 200, "North"),
    ("Acme West Office – BKC", "office", 19.0660, 72.8680, 250, "West"),
    ("Acme South Office – MG Road", "office", 12.9755, 77.6060, 200, "South"),
    ("Mumbai Western Suburbs", "work_area", 19.0900, 72.8550, 8000, "West"),
]
# Waypoints along real roads. ("stop", minutes) entries make the employee stay put.
ROUTES = {
    "siddharth.joshi@acme-demo.in": [  # Mumbai: Andheri → Western Express Hwy → Santacruz → BKC
        (19.1157, 72.8543), ("stop", 25), (19.1075, 72.8537), (19.0990, 72.8530), (19.0905, 72.8520),
        (19.0815, 72.8510), ("stop", 15), (19.0720, 72.8500), (19.0610, 72.8490), (19.0625, 72.8580),
        (19.0660, 72.8680), ("stop", 40), (19.0610, 72.8490), (19.0815, 72.8510), (19.0990, 72.8530),
        (19.1157, 72.8543), ("stop", 10),
    ],
    "lakshmi.s@acme-demo.in": [  # Bengaluru: MG Road → Trinity → Indiranagar 100 Ft Rd → Domlur → Koramangala
        (12.9755, 77.6060), ("stop", 20), (12.9730, 77.6170), (12.9725, 77.6260), (12.9719, 77.6412),
        (12.9784, 77.6408), ("stop", 30), (12.9719, 77.6412), (12.9610, 77.6387), (12.9500, 77.6330),
        (12.9352, 77.6245), ("stop", 25), (12.9450, 77.6200), (12.9600, 77.6100), (12.9755, 77.6060), ("stop", 10),
    ],
    "amit.kumar@acme-demo.in": [  # Delhi: Connaught Place → KG Marg → India Gate → Pragati Maidan → Nizamuddin → Lajpat Nagar
        (28.6315, 77.2167), ("stop", 20), (28.6230, 77.2240), (28.6129, 77.2295), (28.6180, 77.2440),
        ("stop", 15), (28.6050, 77.2450), (28.5893, 77.2507), (28.5780, 77.2470), (28.5677, 77.2433),
        ("stop", 35), (28.5893, 77.2507), (28.6129, 77.2295), (28.6315, 77.2167), ("stop", 10),
    ],
}
SPEED_MPS = 20 / 3.6
STEP_S = 60


def previous_working_day(tz: str, days: list[int]) -> str:
    d = utcnow().astimezone(ZoneInfo(tz)).date() - timedelta(days=1)
    while d.weekday() not in days:
        d -= timedelta(days=1)
    return d.isoformat()


def build_points(waypoints, start: datetime, rnd: random.Random) -> list[tuple[datetime, float, float]]:
    pts, t = [], start
    last = None
    for wp in waypoints:
        if wp[0] == "stop":
            for _ in range(int(wp[1] * 60 / STEP_S)):
                t += timedelta(seconds=STEP_S)
                pts.append((t, last[0] + rnd.uniform(-0.00004, 0.00004), last[1] + rnd.uniform(-0.00004, 0.00004)))
            continue
        if last is None:
            pts.append((t, wp[0], wp[1]))
        else:
            dist = geo.haversine_m(last[0], last[1], wp[0], wp[1])
            steps = max(1, int(dist / (SPEED_MPS * STEP_S)))
            for i in range(1, steps + 1):
                t += timedelta(seconds=STEP_S)
                pts.append((t, last[0] + (wp[0] - last[0]) * i / steps, last[1] + (wp[1] - last[1]) * i / steps))
        last = wp
    return pts


async def seed_tracking() -> None:
    company = await db.companies.find_one({"seed_key": SEED_KEY})
    if not company:
        return
    cid = str(company["_id"])
    tz = company.get("timezone", "Asia/Kolkata")
    regions = {r["name"]: str(r["_id"]) async for r in db.regions.find({"company_id": cid})}
    if not company.get("geofences_seeded"):
        for name, typ, lat, lng, radius, region in GEOFENCES:
            await db.geofences.insert_one({
                "company_id": cid, "name": name, "type": typ, "lat": lat, "lng": lng,
                "center": {"type": "Point", "coordinates": [lng, lat]}, "radius_m": radius,
                "address": None, "region_ids": [regions[region]] if region in regions else [],
                "assigned_user_ids": [], "is_demo": True, "created_at": utcnow(),
            })
        await db.companies.update_one({"_id": company["_id"]}, {"$set": {"geofences_seeded": True}})

    date = previous_working_day(tz, tr.SETTINGS_DEFAULTS["working_days"])
    fences = await db.geofences.find({"company_id": cid}).to_list(100)
    for email, waypoints in ROUTES.items():
        user = await db.users.find_one({"email": email, "company_id": cid})
        if not user:
            continue
        uid = str(user["_id"])
        if await db.location_points.count_documents({"user_id": uid, "is_sample": True, "date": date}, limit=1):
            continue
        await db.location_points.delete_many({"user_id": uid, "is_sample": True})
        await db.attendance.delete_many({"user_id": uid, "is_sample": True})
        await db.timeline_events.delete_many({"user_id": uid, "is_sample": True})
        rnd = random.Random(f"{email}-{date}")
        start = datetime.fromisoformat(f"{date}T09:12:00").replace(tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)
        raw = build_points(waypoints, start, rnd)
        docs = []
        for i, (t, lat, lng) in enumerate(raw):
            docs.append({
                "company_id": cid, "user_id": uid, "client_point_id": f"sample-{date}-{i}",
                "point": {"type": "Point", "coordinates": [lng, lat]}, "lat": lat, "lng": lng,
                "accuracy": round(rnd.uniform(6, 22), 1), "speed": None, "heading": None,
                "battery": round(max(0.2, 0.96 - i * 0.0012), 2), "is_mock": False,
                "recorded_at": t, "received_at": t, "date": date, "source": "sample", "is_sample": True, "risk": [],
            })
        await db.location_points.insert_many(docs)
        first, last = docs[0], docs[-1]
        await db.attendance.update_one({"user_id": uid, "date": date}, {"$setOnInsert": {
            "company_id": cid, "user_id": uid, "date": date, "status": "checked_out", "is_sample": True,
            "check_in": {"at": first["recorded_at"], "lat": first["lat"], "lng": first["lng"], "accuracy": first["accuracy"],
                         "place": "Sample data", "low_accuracy_label": None},
            "check_out": {"at": last["recorded_at"], "lat": last["lat"], "lng": last["lng"], "accuracy": last["accuracy"],
                          "place": "Sample data"},
            "created_at": utcnow()}}, upsert=True)
        inside_ids: set = set()
        for p in docs:
            now_inside = {str(g["_id"]) for g in fences if tr.inside(g, p)}
            for g in fences:
                gid = str(g["_id"])
                if gid in now_inside - inside_ids or gid in inside_ids - now_inside:
                    entered = gid in now_inside
                    await db.timeline_events.insert_one({
                        "company_id": cid, "user_id": uid, "date": date, "at": p["recorded_at"],
                        "type": "geofence_enter" if entered else "geofence_exit",
                        "label": f"{'Entered' if entered else 'Left'} {g['name']}", "geofence_id": gid, "is_sample": True})
            inside_ids = now_inside
        logging.getLogger(__name__).info("Seeded %d sample points for %s on %s", len(docs), email, date)
