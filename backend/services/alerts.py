"""Phase 7 alerts + escalation (REQ-290..303). Alerts live in `exceptions` with a unique `alert_key`.

Rules are deterministic and idempotent: the unique key prevents duplicate alerts, and escalation
levels are claimed with conditional updates, so re-running a job never sends a step twice (Q-50).
"""
from datetime import date as date_cls, timedelta
from typing import Optional

from pymongo.errors import DuplicateKeyError

from core.db import db
from core.models import ADMIN, FE, RM, SA, Company, utcnow
from services import geo, notify
from services import tracking as tr
from services.crm import to_oid

ALERT_TYPES = {
    "missed_checkin": ("Missed check-in", "high"),
    "late_arrival": ("Late arrival", "medium"),
    "incomplete_report": ("Incomplete meeting report", "medium"),
    "overdue_follow_up": ("Overdue follow-up", "medium"),
    "likely_late": ("Likely late", "medium"),
    "likely_miss": ("Likely to miss visits", "high"),
    "long_break": ("Long break", "medium"),
}


def minutes(company: Company, key: str) -> int:
    return int(tr.settings_for(company)[key])


async def managers_of(user: dict) -> list[dict]:
    m = await db.users.find_one({"_id": to_oid(user["manager_id"]), "status": "active"}) if user.get("manager_id") else None
    return [m] if m else []


async def raise_alert(company: Company, user: dict, type_: str, label: str, key: str, ref: Optional[dict] = None,
                      notify_supervisor: bool = True, at=None) -> Optional[dict]:
    """Create once per key; notify the employee and their supervisor (in-app → push/email via channels)."""
    now = utcnow()
    at = at or now
    doc = {"company_id": company.id, "user_id": str(user["_id"]), "user_name": user["name"], "type": type_, "label": label,
           "severity": ALERT_TYPES[type_][1], "status": "open", "date": geo.local_date(company.timezone, at), "started_at": at,
           "lat": None, "lng": None, "alert_key": key, "ref": ref, "is_alert": True, "escalation_level": 0, "escalations": [],
           "created_at": now, "updated_at": now}
    try:
        res = await db.exceptions.insert_one(doc)
    except DuplicateKeyError:
        return None
    doc["_id"] = res.inserted_id
    link = {"type": "alert", "id": str(res.inserted_id)}
    await notify.send(company.id, str(user["_id"]), "alert", label, "", link=link, dedupe=f"alert:{key}:emp", tz=company.timezone)
    if notify_supervisor:
        for m in await managers_of(user):
            await notify.send(company.id, str(m["_id"]), "alert", f"{label} — {user['name']}", "", link=link,
                              dedupe=f"alert:{key}:sup", tz=company.timezone)
    return doc


async def relabel(key: str, label: str) -> None:
    await db.exceptions.update_one({"alert_key": key, "status": {"$ne": "resolved"}}, {"$set": {"label": label, "updated_at": utcnow()}})


async def auto_resolve(key: str, why: str) -> int:
    """REQ-297 / REQ-302: fixed problems close the alert and stop escalation."""
    res = await db.exceptions.update_many({"alert_key": key, "status": {"$in": ["open", "acknowledged"]}},
                                          {"$set": {"status": "resolved", "resolved_at": utcnow(), "resolution": {"auto": True, "note": why}}})
    return res.modified_count


# ---------------- Hooks called from routers ----------------
async def on_check_in(company: Company, user_id: str) -> None:
    await auto_resolve(f"mci:{user_id}:{geo.local_date(company.timezone, utcnow())}", "Checked in")


async def on_arrival(company: Company, m: dict, user: dict) -> None:
    """REQ-291: arrival later than start + late tolerance."""
    arr = (m.get("arrival") or {}).get("at") or utcnow()
    late = int((arr - m["start_at"]).total_seconds() // 60)
    if late > minutes(company, "late_tolerance_min"):
        label = f"Late arrival: {m['customer_name']} by {late} min"
        if not await raise_alert(company, user, "late_arrival", label, f"late:{m['_id']}", {"type": "meeting", "id": str(m["_id"])}):
            await relabel(f"late:{m['_id']}", label)


async def on_report(mid: str) -> None:
    await auto_resolve(f"rep:{mid}", "Report submitted")


async def on_follow_up_closed(fid: str) -> None:
    await auto_resolve(f"fu:{fid}", "Follow-up done")


# ---------------- Scheduled rules ----------------
async def run_company(company: Company, now=None) -> dict:
    now = now or utcnow()
    tz = company.timezone
    s = tr.settings_for(company)
    today = geo.local_date(tz, now)
    day0, _ = geo.day_bounds(tz, today)
    sh, eh = geo.parse_hhmm(s["start"]), geo.parse_hhmm(s["end"])
    work_start = day0 + timedelta(hours=sh.hour, minutes=sh.minute)
    work_end = day0 + timedelta(hours=eh.hour, minutes=eh.minute)
    from services import hr
    working_day = date_cls.fromisoformat(today).weekday() in s["working_days"]
    users = {str(u["_id"]): u async for u in db.users.find({"company_id": company.id, "role": FE, "status": "active"})}
    on_leave = await hr.leave_user_ids(company.id, today)
    raised = 0
    # REQ-351 break longer than the max
    async for a in db.attendance.find({"company_id": company.id, "date": today, "check_out": None, "breaks.0": {"$exists": True}}):
        b = a["breaks"][-1]
        if not b.get("end") and a["user_id"] in users and now - b["start"] >= timedelta(minutes=s["max_break_min"]):
            mins = int((now - b["start"]).total_seconds() // 60)
            if await raise_alert(company, users[a["user_id"]], "long_break", f"Long break: {b['kind']} {mins} min",
                                 f"brk:{a['user_id']}:{today}:{len(a['breaks'])}", at=now):
                raised += 1
    # REQ-290 missed check-in
    if working_day and now >= work_start + timedelta(minutes=s["missed_checkin_min"]):
        checked = {a["user_id"] async for a in db.attendance.find({"company_id": company.id, "date": today, "is_sample": {"$ne": True}}, {"user_id": 1})}
        for uid, u in users.items():
            if uid in on_leave or await hr.is_holiday(company, today, u.get("branch_id")):  # REQ-343/347
                continue
            if uid in checked:
                await auto_resolve(f"mci:{uid}:{today}", "Checked in")
            elif await raise_alert(company, u, "missed_checkin", "Missed check-in", f"mci:{uid}:{today}", at=now):
                raised += 1
    tol = s["late_tolerance_min"]
    # REQ-292 Fixed meeting passed start + tolerance with no arrival
    async for m in db.meetings.find({"company_id": company.id, "date": today, "timing": "fixed", "status": "planned",
                                     "employee_id": {"$in": list(users)}, "start_at": {"$lt": now - timedelta(minutes=tol)}}):
        late = int((now - m["start_at"]).total_seconds() // 60)
        label = f"Late arrival: {m['customer_name']} by {late} min"
        if await raise_alert(company, users[m["employee_id"]], "late_arrival", label, f"late:{m['_id']}", {"type": "meeting", "id": str(m["_id"])}, at=now):
            raised += 1
        else:
            await relabel(f"late:{m['_id']}", label)
    # REQ-293 / REQ-294 report pending past threshold or at end of day
    thr = s["report_threshold_min"]
    async for m in db.meetings.find({"company_id": company.id, "status": "report_pending", "employee_id": {"$in": list(users)}}):
        dep = (m.get("departure") or {}).get("at") or m.get("end_at")
        if (dep and dep + timedelta(minutes=thr) <= now) or (m["date"] < today) or (m["date"] == today and now >= work_end):
            if await raise_alert(company, users[m["employee_id"]], "incomplete_report", f"Incomplete meeting report: {m['customer_name']}",
                                 f"rep:{m['_id']}", {"type": "meeting", "id": str(m["_id"])}, at=now):
                raised += 1
    # REQ-295 overdue follow-ups
    async for f in db.follow_ups.find({"company_id": company.id, "status": {"$in": ["open", "in_progress"]}, "due_at": {"$lt": now},
                                       "responsible_id": {"$in": list(users)}}):
        if await raise_alert(company, users[f["responsible_id"]], "overdue_follow_up", f"Overdue follow-up: {f['customer_name']}",
                             f"fu:{f['_id']}", {"type": "follow_up", "id": str(f["_id"])}, at=now):
            raised += 1
    # REQ-297 auto-resolve what was fixed elsewhere
    async for e in db.exceptions.find({"company_id": company.id, "is_alert": True, "status": {"$in": ["open", "acknowledged"]},
                                       "type": {"$in": ["incomplete_report", "overdue_follow_up"]}}):
        ref = e.get("ref") or {}
        if ref.get("type") == "meeting":
            m = await db.meetings.find_one({"_id": to_oid(ref["id"])}, {"status": 1})
            if not m or m["status"] != "report_pending":
                await auto_resolve(e["alert_key"], "Report submitted")
        elif ref.get("type") == "follow_up":
            f = await db.follow_ups.find_one({"_id": to_oid(ref["id"])}, {"status": 1})
            if not f or f["status"] not in ("open", "in_progress"):
                await auto_resolve(e["alert_key"], "Follow-up done")
    esc = await escalate_company(company, now)
    return {"raised": raised, "escalated": esc}


async def escalate_company(company: Company, now=None) -> int:
    """REQ-299/300: level 1 → supervisor(s) after the employee window; level 2 → RM + Admins after the supervisor window."""
    now = now or utcnow()
    s = tr.settings_for(company)
    sent = 0
    w1, w2 = timedelta(minutes=s["escalation_employee_min"]), timedelta(minutes=s["escalation_supervisor_min"])
    async for e in db.exceptions.find({"company_id": company.id, "is_alert": True, "status": "open", "escalation_level": {"$lt": 2}}):
        level = e.get("escalation_level", 0)
        last = e["created_at"] if level == 0 else e["escalations"][-1]["at"]
        if now < last + (w1 if level == 0 else w2):
            continue
        user = await db.users.find_one({"_id": to_oid(e["user_id"])})
        if not user:
            continue
        sups = await managers_of(user)
        if level == 0:
            targets = sups
        else:
            rms = []
            for sp in sups:
                rms += [m for m in await managers_of(sp) if m.get("role") == RM]
            admins = await db.users.find({"company_id": company.id, "role": {"$in": [ADMIN, SA]}, "status": "active"}).to_list(50)
            targets = {str(t["_id"]): t for t in rms + admins}.values()
            targets = list(targets)
        step = {"level": level + 1, "at": now, "to": [{"id": str(t["_id"]), "name": t["name"], "role": t["role"]} for t in targets]}
        # claim the step atomically: only the run that moves level N → N+1 sends it (REQ-303)
        res = await db.exceptions.update_one({"_id": e["_id"], "status": "open", "escalation_level": level},
                                             {"$set": {"escalation_level": level + 1, "updated_at": now}, "$push": {"escalations": step}})
        if not res.modified_count:
            continue
        title = f"Escalated: {e['label']} — {e['user_name']}"
        for t in targets:
            await notify.send(company.id, str(t["_id"]), "escalation", title, f"Level {level + 1}", link={"type": "alert", "id": str(e["_id"])},
                              dedupe=f"esc:{e['_id']}:{level + 1}:{t['_id']}", tz=company.timezone,
                              data={"email_lines": [title, f"Escalation level {level + 1}. Open the alert to acknowledge or resolve it."]})
            sent += 1
    return sent


async def run_all() -> None:
    async for c in db.companies.find({}):
        await run_company(Company.from_mongo(c))


def alert_out(e: dict, tz: str) -> dict:
    return {"id": str(e["_id"]), "user": {"id": e["user_id"], "name": e["user_name"]}, "type": e["type"], "label": e["label"],
            "severity": e["severity"], "status": e["status"], "date": e["date"], "time": geo.hhmm(tz, e["started_at"]),
            "is_alert": bool(e.get("is_alert")), "ref": e.get("ref"), "escalation_level": e.get("escalation_level", 0),
            "escalations": [{"level": x["level"], "at": x["at"].isoformat(), "time": geo.hhmm(tz, x["at"]), "date": geo.local_date(tz, x["at"]),
                             "to": x["to"]} for x in e.get("escalations", [])],
            "acknowledged": _act(e.get("acknowledged"), tz), "resolution": _act(e.get("resolution"), tz)}


def _act(a: Optional[dict], tz: str) -> Optional[dict]:
    if not a:
        return None
    return {**{k: v for k, v in a.items() if k != "at"}, "at": a["at"].isoformat() if a.get("at") else None,
            "time": geo.hhmm(tz, a["at"]) if a.get("at") else None}
