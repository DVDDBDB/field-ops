"""Daily, team, end-of-day AI briefing and weekly management summaries (REQ-304..309).

Stored once per (recipient, kind, period) — the unique index makes the scheduler idempotent.
Every summary is computed with the recipient's own Ctx, so Phase 1 visibility applies (Q-52).
"""
import logging
from datetime import date as date_cls, timedelta
from typing import Optional

from pymongo.errors import DuplicateKeyError

from core.db import db
from core.deps import Ctx
from core.models import ADMIN, FE, RM, SA, SUP, Company, User, utcnow
from services import ai7, geo, notify, reporting, webscope
from services import tracking as tr
from services.crm import iso, to_oid

log = logging.getLogger("summaries")
KIND_TITLE = {"daily": "Your day", "team": "Team summary", "briefing": "End-of-day AI briefing", "weekly": "Weekly management summary"}


def job_ctx(user: dict, company: Company) -> Ctx:
    return Ctx(user=User.from_mongo(user), company=company, sid="job")


async def employee_day(company: Company, uid: str, d: str) -> dict:
    ms = await db.meetings.find({"company_id": company.id, "employee_id": uid, "date": d, "status": {"$ne": "cancelled"}}).to_list(200)
    att = await db.attendance.find_one({"user_id": uid, "date": d, "is_sample": {"$ne": True}})
    mins, no_checkout = 0, False
    if att and att.get("check_in"):
        cin = att["check_in"]["at"]
        end = (att.get("check_out") or {}).get("at")
        if not end:  # no check-out: up to the working-day end or the last recorded activity, whichever is earlier
            no_checkout = True
            s = tr.settings_for(company)
            e = geo.parse_hhmm(s["end"])
            day_end = geo.day_bounds(company.timezone, d)[0] + timedelta(hours=e.hour, minutes=e.minute)
            end = min(day_end, await last_activity(uid, d, ms, cin))
        brk = sum(int(((b.get("end") or end) - b["start"]).total_seconds() // 60) for b in att.get("breaks") or [])
        mins = max(0, int((end - cin).total_seconds() // 60) - brk)
    tomorrow = (date_cls.fromisoformat(d) + timedelta(days=1)).isoformat()
    fus = await db.follow_ups.count_documents({"responsible_id": uid, "date": tomorrow, "status": {"$in": ["open", "in_progress"]}})
    u = await db.users.find_one({"_id": to_oid(uid)})
    ctx = Ctx(user=User.from_mongo(u), company=company, sid="job")
    km = await reporting.km_total(ctx, [uid], d, d)
    return {"employee": (u or {}).get("name", ""), "employee_id": uid, "planned": len(ms),
            "completed": sum(m["status"] == "completed" for m in ms), "missed": sum(m["status"] == "missed" for m in ms),
            "pending_reports": sum(m["status"] == "report_pending" for m in ms), "km": km,
            "hours_worked": tr.hours_label(mins) + (" (no check-out)" if no_checkout else ""), "minutes_worked": mins,
            "no_checkout": no_checkout, "follow_ups_tomorrow": fus, "checked_in": bool(att)}


async def last_activity(uid: str, d: str, ms: list[dict], cin):
    """Latest real event of the day: GPS point, arrival, departure or report submission."""
    p = await db.location_points.find_one({"user_id": uid, "date": d, "is_sample": {"$ne": True}}, sort=[("recorded_at", -1)])
    times = [cin] + ([p["recorded_at"]] if p else [])
    for m in ms:
        times += [x for x in ((m.get("arrival") or {}).get("at"), (m.get("departure") or {}).get("at"),
                              (m.get("report") or {}).get("submitted_at")) if x]
    return max(times)


def totals(rows: list[dict]) -> dict:
    keys = ("planned", "completed", "missed", "pending_reports", "follow_ups_tomorrow", "minutes_worked")
    t = {k: sum(r[k] for r in rows) for k in keys}
    t["km"] = round(sum(r["km"] for r in rows), 2)
    t["no_checkout"] = sum(bool(r.get("no_checkout")) for r in rows)
    t["hours_worked"] = tr.hours_label(t["minutes_worked"]) + (f" ({t['no_checkout']} without check-out)" if t["no_checkout"] else "")
    return t


async def store(company: Company, user: dict, kind: str, period: str, title: str, stats: dict, rows: list, ai_text: Optional[str],
                lines: list[str], table: Optional[list] = None) -> Optional[dict]:
    doc = {"company_id": company.id, "user_id": str(user["_id"]), "kind": kind, "period": period, "title": title, "stats": stats,
           "rows": rows, "ai_text": ai_text, "created_at": utcnow()}
    try:
        res = await db.summaries.insert_one(doc)
    except DuplicateKeyError:
        return None
    doc["_id"] = res.inserted_id
    s = tr.settings_for(company)
    await notify.send(company.id, str(user["_id"]), "summary", title, lines[0] if lines else "", link={"type": "summary", "id": str(res.inserted_id)},
                      dedupe=f"sum:{user['_id']}:{kind}:{period}", tz=company.timezone,
                      data={"email_lines": lines, "email_table": table, "no_email": not s["email_summaries"]})
    return doc


def day_lines(r: dict) -> list[str]:
    return [f"Visits completed: {r['completed']} · missed: {r['missed']} · pending reports: {r['pending_reports']}",
            f"Distance (GPS): {r['km']} km · hours worked: {r['hours_worked']}",
            f"Follow-ups due tomorrow: {r['follow_ups_tomorrow']}"]


TABLE_HEAD = ["Employee", "Done", "Missed", "Pending", "km", "Hours"]


def table(rows: list[dict]) -> list[list]:
    return [TABLE_HEAD] + [[r["employee"], r["completed"], r["missed"], r["pending_reports"], r["km"], r["hours_worked"]] for r in rows]


async def daily_for(company: Company, d: str) -> int:
    """REQ-304 + REQ-305."""
    made = 0
    fes = await db.users.find({"company_id": company.id, "role": FE, "status": "active"}).to_list(5000)
    day_rows = {}
    for u in fes:
        r = await employee_day(company, str(u["_id"]), d)
        day_rows[str(u["_id"])] = r
        if not (r["planned"] or r["checked_in"]):
            continue
        if await store(company, u, "daily", d, f"Your day — {d}", r, [], None, day_lines(r)):
            made += 1
    async for sup in db.users.find({"company_id": company.id, "role": {"$in": [SUP]}, "status": "active"}):
        team = await webscope.people(job_ctx(sup, company), include_inactive=False)
        rows = [day_rows[str(t["_id"])] for t in team if str(t["_id"]) in day_rows]
        if not rows:
            continue
        t = totals(rows)
        lines = [f"Team of {len(rows)}: {t['completed']} completed, {t['missed']} missed, {t['pending_reports']} pending reports",
                 f"Distance (GPS): {t['km']} km · hours worked: {t['hours_worked']}"]
        if await store(company, sup, "team", d, f"Team summary — {d}", t, rows, None, lines, table(rows)):
            made += 1
    return made


async def scoped_rows(company: Company, user: dict, d0: str, d1: str) -> list[dict]:
    people = await webscope.people(job_ctx(user, company), include_inactive=False)
    out = []
    for p in people:
        rs = [await employee_day(company, str(p["_id"]), d) for d in _days(d0, d1)]
        agg = {k: sum(r[k] for r in rs) for k in ("planned", "completed", "missed", "pending_reports", "minutes_worked")}
        agg.update({"employee": p["name"], "employee_id": str(p["_id"]), "km": round(sum(r["km"] for r in rs), 2),
                    "follow_ups_tomorrow": rs[-1]["follow_ups_tomorrow"] if rs else 0})
        agg["no_checkout"] = any(r["no_checkout"] for r in rs)
        agg["hours_worked"] = tr.hours_label(agg["minutes_worked"]) + (" (no check-out)" if agg["no_checkout"] else "")
        out.append(agg)
    return out


def _days(d0: str, d1: str) -> list[str]:
    a, b = date_cls.fromisoformat(d0), date_cls.fromisoformat(d1)
    return [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


async def briefing_for(company: Company, d: str) -> int:
    """REQ-306: Admins/Super Admins, AI words only computed stats; REQ-309 fallback."""
    made = 0
    async for adm in db.users.find({"company_id": company.id, "role": {"$in": [ADMIN, SA]}, "status": "active"}):
        rows = await scoped_rows(company, adm, d, d)
        t = totals(rows) if rows else totals([])
        open_alerts = await db.exceptions.count_documents({"company_id": company.id, "is_alert": True, "status": "open"})
        overdue = await db.follow_ups.count_documents({"company_id": company.id, "status": {"$in": ["open", "in_progress"]}, "due_at": {"$lt": utcnow()}})
        stats = {**t, "employees": len(rows), "open_alerts": open_alerts, "overdue_follow_ups": overdue}
        payload = {"date": d, "totals": stats, "employees": [{k: r[k] for k in ("employee", "completed", "missed", "pending_reports", "km",
                                                                                "hours_worked", "no_checkout")} for r in rows]}
        ai = None
        if webscope.ai_enabled(company, "ai_summaries"):
            ai = await ai7.words("You write an end-of-day briefing for the admin of an Indian field-sales team. Three short sections titled "
                                 "Highlights, Problems and Recommended actions for tomorrow, 2-3 sentences each.", payload, "Write the briefing.")
        lines = [f"{stats['completed']} visits completed, {stats['missed']} missed, {stats['pending_reports']} reports pending",
                 f"{stats['open_alerts']} open alerts · {stats['overdue_follow_ups']} overdue follow-ups · {stats['km']} km travelled",
                 ai or ai7.BRIEFING_UNAVAILABLE]
        if await store(company, adm, "briefing", d, f"End-of-day AI briefing — {d}", stats, rows, ai, lines, table(rows)):
            made += 1
    return made


async def weekly_for(company: Company, monday: str) -> int:
    """REQ-307: previous Mon–Sun for Admins and RMs (RM version covers only their regions via scope)."""
    d1 = (date_cls.fromisoformat(monday) - timedelta(days=1)).isoformat()
    d0 = (date_cls.fromisoformat(monday) - timedelta(days=7)).isoformat()
    made = 0
    async for u in db.users.find({"company_id": company.id, "role": {"$in": [ADMIN, SA, RM]}, "status": "active"}):
        ctx = job_ctx(u, company)
        ids = [str(p["_id"]) for p in await webscope.people(ctx, include_inactive=False)]
        trend = []
        for d in _days(d0, d1):
            ms = await db.meetings.find({"company_id": company.id, "employee_id": {"$in": ids}, "date": d, "status": {"$ne": "cancelled"}},
                                        {"status": 1}).to_list(5000)
            done = sum(m["status"] == "completed" for m in ms)
            trend.append({"date": d, "planned": len(ms), "completed": done, "rate": round(100 * done / len(ms)) if ms else 0})
        rows = await scoped_rows(company, u, d0, d1)
        ranked = sorted(rows, key=lambda r: (-r["completed"], r["employee"]))
        km = round(sum(r["km"] for r in rows), 2)
        done = sum(r["completed"] for r in rows)
        overdue = await db.follow_ups.count_documents({"company_id": company.id, "responsible_id": {"$in": ids},
                                                       "status": {"$in": ["open", "in_progress"]}, "due_at": {"$lt": utcnow()}})
        stats = {"from": d0, "to": d1, "completed": done, "planned": sum(r["planned"] for r in rows), "km": km,
                 "km_per_completed_visit": round(km / done, 2) if done else None, "overdue_follow_ups": overdue,
                 "top": [{"employee": r["employee"], "completed": r["completed"]} for r in ranked[:3]],
                 "bottom": [{"employee": r["employee"], "completed": r["completed"]} for r in ranked[-3:][::-1]] if ranked else [],
                 "trend": trend}
        ai = None
        if webscope.ai_enabled(company, "ai_summaries"):
            ai = await ai7.words("You write a short weekly narrative (4-5 sentences) for the management of an Indian field-sales team.",
                                 stats, "Summarise the week: trend, top and bottom performers, travel efficiency, overdue follow-ups.")
        lines = [f"Week {d0} to {d1}: {done} of {stats['planned']} visits completed",
                 f"Travel: {km} km" + (f" · {stats['km_per_completed_visit']} km per completed visit" if done else ""),
                 f"Overdue follow-ups: {overdue}", ai or ai7.BRIEFING_UNAVAILABLE]
        if await store(company, u, "weekly", monday, f"Weekly management summary — {d0} to {d1}", stats, rows, ai, lines, table(rows)):
            made += 1
    return made


async def run_company(company: Company, now=None) -> dict:
    now = now or utcnow()
    tz = company.timezone
    s = tr.settings_for(company)
    today = geo.local_date(tz, now)
    day0, _ = geo.day_bounds(tz, today)
    e = geo.parse_hhmm(s["end"])
    end = day0 + timedelta(hours=e.hour, minutes=e.minute)
    out = {}
    if date_cls.fromisoformat(today).weekday() in s["working_days"]:
        if now >= end + timedelta(minutes=s["daily_summary_offset_min"]) and not await _done(company, "daily", today):
            out["daily"] = await daily_for(company, today)
            await _mark(company, "daily", today)
        if now >= end + timedelta(minutes=s["briefing_offset_min"]) and not await _done(company, "briefing", today):
            out["briefing"] = await briefing_for(company, today)
            await _mark(company, "briefing", today)
    w = geo.parse_hhmm(s["weekly_summary_time"])
    if date_cls.fromisoformat(today).weekday() == 0 and now >= day0 + timedelta(hours=w.hour, minutes=w.minute) \
            and not await _done(company, "weekly", today):
        out["weekly"] = await weekly_for(company, today)
        await _mark(company, "weekly", today)
    return out


async def _done(company: Company, kind: str, period: str) -> bool:
    return bool(await db.job_markers.find_one({"_id": f"sum:{company.id}:{kind}:{period}"}))


async def _mark(company: Company, kind: str, period: str) -> None:
    try:
        await db.job_markers.insert_one({"_id": f"sum:{company.id}:{kind}:{period}", "at": utcnow()})
    except DuplicateKeyError:
        pass


async def run_all() -> None:
    async for c in db.companies.find({}):
        await run_company(Company.from_mongo(c))


def summary_out(s: dict, tz: str, full: bool = False) -> dict:
    o = {"id": str(s["_id"]), "kind": s["kind"], "kind_label": KIND_TITLE[s["kind"]], "period": s["period"], "title": s["title"],
         "created_at": iso(s["created_at"]), "time": geo.hhmm(tz, s["created_at"]), "date": geo.local_date(tz, s["created_at"]),
         "headline": _headline(s)}
    if full:
        o.update({"stats": s["stats"], "rows": s.get("rows", []), "ai_text": s.get("ai_text"),
                  "ai_note": None if s.get("ai_text") or s["kind"] in ("daily", "team") else ai7.BRIEFING_UNAVAILABLE})
    return o


def _headline(s: dict) -> str:
    st = s["stats"]
    return f"{st.get('completed', 0)} completed · {st.get('missed', 0) if 'missed' in st else st.get('planned', 0) - st.get('completed', 0)} " \
           f"{'missed' if 'missed' in st else 'not completed'} · {st.get('km', 0)} km"
