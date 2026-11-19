"""AI Supervisor Assistant — "Needs attention" (REQ-310..314).

Rules detect items deterministically; Claude only ranks and words them, using only the item's numbers.
"""
import hashlib
import json
from datetime import timedelta

from core.db import db
from core.deps import Ctx
from core.models import utcnow
from services import ai7, geo, webscope
from services import tracking as tr

BASE = {"escalation": 90, "delayed": 80, "incomplete_report": 60, "overdue_follow_up": 50, "unproductive": 40}


async def detect(ctx: Ctx) -> list[dict]:
    tz = ctx.company.timezone
    s = tr.settings_for(ctx.company)
    now = utcnow()
    today = geo.local_date(tz, now)
    people = {str(p["_id"]): p for p in await webscope.people(ctx, include_inactive=False)}
    ids = list(people)
    items = []
    tol = s["late_tolerance_min"]
    async for m in db.meetings.find({"company_id": ctx.company_id, "employee_id": {"$in": ids}, "date": today, "status": "planned",
                                     "start_at": {"$lt": now - timedelta(minutes=tol)}}):
        late = int((now - m["start_at"]).total_seconds() // 60)
        items.append(_item("delayed", f"m:{m['_id']}", f"Delayed visit: {m['customer_name']}", people[m["employee_id"]],
                           {"minutes_past_start": late, "start_time": m["start_time"], "customer": m["customer_name"]},
                           {"type": "meeting", "id": str(m["_id"])}, BASE["delayed"] + min(late, 9), reassign=True,
                           line=f"{late} min past the {m['start_time']} start and no arrival yet."))
    async for m in db.meetings.find({"company_id": ctx.company_id, "employee_id": {"$in": ids}, "status": "report_pending"}):
        dep = (m.get("departure") or {}).get("at") or m["end_at"]
        hrs = round((now - dep).total_seconds() / 3600, 1)
        items.append(_item("incomplete_report", f"r:{m['_id']}", f"Incomplete report: {m['customer_name']}", people[m["employee_id"]],
                           {"hours_since_departure": hrs, "customer": m["customer_name"]}, {"type": "meeting", "id": str(m["_id"])},
                           BASE["incomplete_report"] + min(int(hrs), 9), line=f"Report still pending {hrs} h after leaving the site."))
    async for f in db.follow_ups.find({"company_id": ctx.company_id, "responsible_id": {"$in": ids}, "status": {"$in": ["open", "in_progress"]},
                                       "due_at": {"$lt": now}}):
        days = max(0, (now - f["due_at"]).days)
        items.append(_item("overdue_follow_up", f"f:{f['_id']}", f"Overdue follow-up: {f['customer_name']}", people[f["responsible_id"]],
                           {"days_overdue": days, "due_date": f["date"], "customer": f["customer_name"]}, {"type": "follow_up", "id": str(f["_id"])},
                           BASE["overdue_follow_up"] + min(days, 9), line=f"Due {f['date']}, {days} days overdue."))
    async for e in db.exceptions.find({"company_id": ctx.company_id, "user_id": {"$in": ids}, "is_alert": True, "status": "open",
                                       "escalation_level": {"$gte": 1}}):
        items.append(_item("escalation", f"e:{e['_id']}", f"Escalated: {e['label']}", people[e["user_id"]],
                           {"escalation_level": e["escalation_level"]}, {"type": "alert", "id": str(e["_id"])},
                           BASE["escalation"] + e["escalation_level"], line=f"Open alert, escalated to level {e['escalation_level']}."))
    # REQ-313 unproductive schedule (employees with a schedule today)
    by_emp: dict = {}
    async for m in db.meetings.find({"company_id": ctx.company_id, "employee_id": {"$in": ids}, "date": today, "status": {"$ne": "cancelled"}}):
        by_emp.setdefault(m["employee_id"], []).append(m)
    for uid, ms in by_emp.items():
        ms.sort(key=lambda m: m["start_at"])
        idle = sum(max(0, int((b["start_at"] - a["end_at"]).total_seconds() // 60)) for a, b in zip(ms, ms[1:]))
        reasons, facts = [], {"visits": len(ms), "idle_minutes": idle, "min_visits": s["unproductive_min_visits"], "idle_limit": s["unproductive_idle_min"]}
        if len(ms) < s["unproductive_min_visits"]:
            reasons.append(f"only {len(ms)} visits planned")
        if idle > s["unproductive_idle_min"]:
            reasons.append(f"{idle} min of idle gaps")
        if reasons:
            items.append(_item("unproductive", f"u:{uid}:{today}", f"Unproductive schedule: {people[uid]['name']}", people[uid], facts,
                               {"type": "plan", "id": uid, "date": today}, BASE["unproductive"], line="Today's plan has " + " and ".join(reasons) + "."))
    return items


def _item(type_, id_, title, emp, facts, link, urgency, line, reassign=False):
    actions = ["open", "remind"] + (["reassign"] if reassign else [])
    return {"id": id_, "type": type_, "title": title, "employee": {"id": str(emp["_id"]), "name": emp["name"]}, "facts": facts,
            "link": link, "urgency": urgency, "line": line, "ai": False, "actions": actions}


async def needs_attention(ctx: Ctx) -> dict:
    items = sorted(await detect(ctx), key=lambda i: (-i["urgency"], i["title"]))
    if not items:
        return {"items": [], "ai": False, "message": "Nothing needs attention right now"}
    payload = [{"item_id": i["id"], "type": i["type"], "title": i["title"], "employee": i["employee"]["name"], "facts": i["facts"]} for i in items[:15]]
    h = hashlib.sha1(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    cache = await db.assistant_cache.find_one({"_id": ctx.user_id})
    ai = cache["result"] if cache and cache.get("hash") == h else None
    if ai is None:
        ai = await ai7.json_out("You help an Indian field-sales supervisor decide what to act on first. Rank the items by urgency and write one plain "
                                "line (max 18 words) per item explaining why it matters.", payload,
                                'Return {"items": [{"item_id": "...", "line": "..."}]} ordered most urgent first, using every item_id once.')
        if ai:
            await db.assistant_cache.replace_one({"_id": ctx.user_id}, {"_id": ctx.user_id, "hash": h, "result": ai, "at": utcnow()}, upsert=True)
    if ai and isinstance(ai.get("items"), list):
        by_id = {i["id"]: i for i in items}
        ranked = []
        for x in ai["items"]:
            i = by_id.pop(str(x.get("item_id")), None)
            if i:
                line = str(x.get("line") or "").strip()
                per_item_ok = line and not ai7.unsupported_numbers(line, {"title": i["title"], "facts": i["facts"]})
                ranked.append({**i, "line": line if per_item_ok else i["line"], "ai": bool(per_item_ok)})
        items = ranked + sorted(by_id.values(), key=lambda i: -i["urgency"])
    return {"items": items, "ai": any(i["ai"] for i in items), "message": None}
