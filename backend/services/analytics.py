"""AI performance analytics (REQ-320..323). Deterministic stats; AI only words 3–5 findings."""
import hashlib
import json
from collections import defaultdict

from core.db import db
from core.deps import Ctx
from services import ai7, geo, reporting, webscope
from services import tracking as tr
from core.models import utcnow
from services.crm import to_oid

MOVING_MPS = 1.5  # faster than walking pace → driving


async def compute(ctx: Ctx, d0: str, d1: str, f: dict) -> dict:
    people = await webscope.people(ctx, **f)
    by_id = {str(u["_id"]): u for u in people}
    ms = [m for m in await reporting.meetings_in(ctx, d0, d1, f) if m["status"] != "cancelled" and m.get("employee_id") in by_id]
    s = tr.settings_for(ctx.company)
    # GPS km + drive minutes per employee (real points only)
    pts: dict = defaultdict(list)
    async for p in db.location_points.find({"user_id": {"$in": list(by_id)}, "date": {"$gte": d0, "$lte": d1}, "is_sample": {"$ne": True}},
                                           {"lat": 1, "lng": 1, "accuracy": 1, "recorded_at": 1, "user_id": 1, "date": 1}).sort("recorded_at", 1):
        pts[(p["user_id"], p["date"])].append(p)
    km, drive = defaultdict(float), defaultdict(int)
    for (uid, _), v in pts.items():
        km[uid] += tr.summarize(v, s)["distance_km"]
        acc = geo.accepted_points(v, s["low_accuracy_m"])
        for a, b in zip(acc, acc[1:]):
            dt = (b["recorded_at"] - a["recorded_at"]).total_seconds()
            if 0 < dt <= 300 and geo.d(a, b) / dt >= MOVING_MPS:
                drive[uid] += dt / 60
    trend: dict = defaultdict(lambda: {"planned": 0, "due": 0, "completed": 0, "missed": 0})
    emp: dict = defaultdict(lambda: {"planned": 0, "due": 0, "completed": 0, "missed": 0, "site_minutes": 0, "site_visits": 0})
    now = utcnow()
    for m in ms:
        t, e = trend[m["date"]], emp[m["employee_id"]]
        t["planned"] += 1
        e["planned"] += 1
        if m["end_at"] <= now or m["status"] in ("completed", "missed"):  # completion rate only counts visits already due
            t["due"] += 1
            e["due"] += 1
        if m["status"] in ("completed", "missed"):
            t[m["status"]] += 1
            e[m["status"]] += 1
        mins = (m.get("departure") or {}).get("time_on_site_min")
        if mins is not None:
            e["site_minutes"] += int(mins)
            e["site_visits"] += 1
    rows = []
    for uid, u in sorted(by_id.items(), key=lambda kv: kv[1]["name"]):
        e = emp[uid]
        if not (e["planned"] or km[uid]):
            continue
        k = round(km[uid], 2)
        rows.append({"employee_id": uid, "employee": u["name"], "planned": e["planned"], "due": e["due"], "completed": e["completed"], "missed": e["missed"],
                     "km": k, "km_per_completed_visit": round(k / e["completed"], 2) if e["completed"] else None,
                     "drive_minutes": int(drive[uid]), "site_minutes": e["site_minutes"],
                     "avg_site_minutes": round(e["site_minutes"] / e["site_visits"]) if e["site_visits"] else None,
                     "region_id": (u.get("region_ids") or [None])[0], "branch_id": u.get("branch_id"), "manager_id": u.get("manager_id")})
    names = await _names(rows)
    location = _group(rows, lambda r: names["region"].get(r["region_id"], "No region"), "region")
    branch = _group(rows, lambda r: names["branch"].get(r["branch_id"], "No branch"), "branch")
    supervisor = _group(rows, lambda r: names["user"].get(r["manager_id"], "No supervisor"), "supervisor")
    tot = {k: sum(r[k] for r in rows) for k in ("planned", "due", "completed", "missed", "drive_minutes", "site_minutes")}
    tot["km"] = round(sum(r["km"] for r in rows), 2)
    tot["km_per_completed_visit"] = round(tot["km"] / tot["completed"], 2) if tot["completed"] else None
    sv = sum(emp[r["employee_id"]]["site_visits"] for r in rows)
    tot["avg_site_minutes"] = round(tot["site_minutes"] / sv) if sv else None
    tot["completion_rate"] = round(100 * tot["completed"] / tot["due"]) if tot["due"] else 0
    plans = await db.plans.find({"company_id": ctx.company_id, "employee_id": {"$in": list(by_id)}, "date": {"$gte": d0, "$lte": d1},
                                 "route_km": {"$ne": None}}, {"employee_id": 1, "route_km": 1}).to_list(5000)
    route = None
    if plans:
        planned_km = round(sum(p["route_km"] or 0 for p in plans), 2)
        route = {"planned_route_km": planned_km, "actual_gps_km": tot["km"]}
    return {"from": d0, "to": d1, "totals": tot,
            "completion_trend": [{"date": d, **v, "rate": round(100 * v["completed"] / v["due"]) if v["due"] else 0} for d, v in sorted(trend.items())],
            "per_employee": [{k: v for k, v in r.items() if k not in ("region_id", "branch_id", "manager_id")} for r in rows],
            "workload": [{"employee": r["employee"], "visits": r["planned"]} for r in rows],
            "location": location, "branch": branch, "supervisor": supervisor,
            "route_efficiency": route, "route_note": None if route else "No planned route data (Google Maps key not configured)",
            "travel_efficiency": [{"employee": r["employee"], "km_per_completed_visit": r["km_per_completed_visit"],
                                   "drive_minutes": r["drive_minutes"], "site_minutes": r["site_minutes"]} for r in rows]}


def _group(rows, keyfn, label):
    g: dict = defaultdict(lambda: {"planned": 0, "completed": 0, "missed": 0, "km": 0.0, "employees": 0})
    for r in rows:
        x = g[keyfn(r)]
        for k in ("planned", "completed", "missed"):
            x[k] += r[k]
        x["km"] = round(x["km"] + r["km"], 2)
        x["employees"] += 1
    return [{label: k, **v, "rate": round(100 * v["completed"] / v["planned"]) if v["planned"] else 0} for k, v in sorted(g.items())]


async def _names(rows) -> dict:
    rid = {r["region_id"] for r in rows if r["region_id"]}
    bid = {r["branch_id"] for r in rows if r["branch_id"]}
    uid = {r["manager_id"] for r in rows if r["manager_id"]}
    return {"region": {str(x["_id"]): x["name"] async for x in db.regions.find({"_id": {"$in": [to_oid(i) for i in rid]}}, {"name": 1})},
            "branch": {str(x["_id"]): x["name"] async for x in db.branches.find({"_id": {"$in": [to_oid(i) for i in bid]}}, {"name": 1})},
            "user": {str(x["_id"]): x["name"] async for x in db.users.find({"_id": {"$in": [to_oid(i) for i in uid]}}, {"name": 1})}}


async def insights(ctx: Ctx, data: dict) -> dict:
    """REQ-321: 3–5 findings; every number must exist in the computed stats (Q-51)."""
    payload = {"totals": data["totals"], "per_employee": [{k: r[k] for k in ("employee", "planned", "completed", "missed", "km",
                                                                              "km_per_completed_visit", "drive_minutes", "site_minutes")}
                                                          for r in data["per_employee"]],
               "location": data["location"], "supervisor": data["supervisor"]}
    if not payload["per_employee"]:
        return {"items": [], "message": "Not enough data for insights yet"}
    h = hashlib.sha1(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    cache = await db.analytics_cache.find_one({"_id": f"{ctx.user_id}:{h}"})
    if cache:
        return cache["result"]
    out = await ai7.json_out("You analyse field-sales team performance in India and write plain-language findings for managers.", payload,
                             'Return {"items": [{"text": "...", "section": "per_employee|location|supervisor|totals", "employee": "name or null"}]} '
                             "with 3 to 5 findings, each one sentence. Example style: \"Rahul travelled the most (142 km) but completed the fewest visits (4)\".")
    if not out or not isinstance(out.get("items"), list):
        return {"items": [], "message": "AI insights unavailable right now"}
    names = {r["employee"]: r["employee_id"] for r in data["per_employee"]}
    items = [{"text": str(x.get("text", "")), "link": {"section": x.get("section") or "per_employee",
                                                      "employee_id": names.get(x.get("employee"))}} for x in out["items"][:5] if x.get("text")]
    result = {"items": items, "message": None}
    await db.analytics_cache.insert_one({"_id": f"{ctx.user_id}:{h}", "result": result})
    return result


def export_rep(data: dict) -> dict:
    cols = [["employee", "Employee"], ["planned", "Planned"], ["completed", "Completed"], ["missed", "Missed"], ["km", "km (GPS)"],
            ["km_per_completed_visit", "km / completed"], ["drive_minutes", "Drive min"], ["site_minutes", "On-site min"],
            ["avg_site_minutes", "Avg min at site"]]
    t = data["totals"]
    return {"columns": cols, "rows": data["per_employee"],
            "totals": {k: t.get(k) for k in ("planned", "completed", "missed", "km", "km_per_completed_visit", "drive_minutes", "site_minutes", "avg_site_minutes")}}
