"""Phase 6 reports. One JSON builder per report; PDF/Excel exports render the SAME rows/totals (Q-45)."""
import io
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional

from core.db import db
from core.deps import Ctx
from core.models import utcnow
from services import crm, geo, webscope
from services import tracking as tr

ATT_LABEL = {"checked_in": "Checked in", "checked_out": "Checked out", "not_checked_in": "Not checked in"}


async def attendance(ctx: Ctx, d0: str, d1: str, f: dict) -> dict:
    """REQ-271/273: one row per employee per day, including "Not checked in" rows."""
    tz = ctx.company.timezone
    users = await webscope.people(ctx, **f)
    ids = [str(u["_id"]) for u in users]
    atts = {(a["user_id"], a["date"]): a async for a in db.attendance.find({"company_id": ctx.company_id, "user_id": {"$in": ids},
                                                                             "date": {"$gte": d0, "$lte": d1}, "is_sample": {"$ne": True}})}
    with_att = {k[0] for k in atts}
    users = [u for u in users if u.get("status") == "active" or str(u["_id"]) in with_att]  # inactive people only when they worked
    s = tr.settings_for(ctx.company)
    now = utcnow()
    rows = []
    leaves = {(r["user_id"], d) async for r in db.leave_requests.find({"company_id": ctx.company_id, "user_id": {"$in": ids}, "status": "approved",
                                                                   "from": {"$lte": d1}, "to": {"$gte": d0}})
              for d in webscope.days_between(max(r["from"], d0), min(r["to"], d1))}
    hols = {h["date"]: h["name"] async for h in db.holidays.find({"company_id": ctx.company_id, "date": {"$gte": d0, "$lte": d1}})}
    for d in webscope.days_between(d0, d1):
        working = datetime.fromisoformat(d).weekday() in s["working_days"] and d not in hols
        for u in users:
            uid = str(u["_id"])
            a = atts.get((uid, d))
            st = "not_checked_in" if not a else ("checked_out" if a.get("check_out") else "checked_in")
            mins = tr.working_minutes(a, now) if a else 0
            ci, co = (a or {}).get("check_in") or {}, (a or {}).get("check_out") or {}
            rows.append({"date": d, "employee": u["name"], "employee_id": uid, "employee_code": u.get("employee_code"),
                         "status": st, "status_label": ATT_LABEL[st] if a else ("On leave" if (uid, d) in leaves else
                                                         (f"Holiday: {hols[d]}" if d in hols else (ATT_LABEL[st] if working else "Day off"))),
                         "break_minutes": sum(int(((b.get("end") or now) - b["start"]).total_seconds() // 60) for b in (a or {}).get("breaks") or []),
                         "check_in": geo.hhmm(tz, ci["at"]) if ci else None, "check_in_place": ci.get("place"),
                         "check_out": geo.hhmm(tz, co["at"]) if co else None, "check_out_place": co.get("place"),
                         "working_minutes": mins, "working_hours": tr.hours_label(mins) if a else None,
                         "low_accuracy": bool(ci.get("low_accuracy_label") or co.get("low_accuracy_label")),
                         "demo": bool(u.get("is_demo"))})
    totals = {"rows": len(rows), "checked_in_days": sum(1 for r in rows if r["status"] != "not_checked_in"),
              "not_checked_in_days": sum(1 for r in rows if r["status_label"] == "Not checked in"),
              "working_minutes": sum(r["working_minutes"] for r in rows)}
    totals["working_hours"] = tr.hours_label(totals["working_minutes"])
    return {"columns": [["date", "Date"], ["employee", "Employee"], ["status_label", "Status"], ["check_in", "Check-in"], ["check_in_place", "Check-in place"],
                        ["check_out", "Check-out"], ["check_out_place", "Check-out place"], ["working_hours", "Hours"], ["break_minutes", "Break min"], ["low_accuracy", "Low accuracy"]],
            "rows": rows, "totals": totals}


async def meetings_in(ctx: Ctx, d0: str, d1: str, f: dict, extra: Optional[dict] = None) -> list[dict]:
    flt = {**await crm.meeting_filter(ctx), "date": {"$gte": d0, "$lte": d1}, **(extra or {})}
    if webscope.narrowed(**f):
        flt["employee_id"] = {"$in": [str(u["_id"]) for u in await webscope.people(ctx, **f)]}
    return await db.meetings.find(flt).sort("start_at", 1).to_list(20000)


VISIT_COLS = ["planned", "in_progress", "report_pending", "completed", "missed", "cancelled"]


async def visits(ctx: Ctx, d0: str, d1: str, f: dict, group_by: str = "employee") -> dict:
    ms = await meetings_in(ctx, d0, d1, f)
    sup_names = {}
    if group_by == "supervisor":
        emp_ids = list({m["employee_id"] for m in ms if m.get("employee_id")})
        emps = {str(u["_id"]): u async for u in db.users.find({"_id": {"$in": [crm.to_oid(i) for i in emp_ids]}}, {"manager_id": 1})}
        mgr_ids = list({u.get("manager_id") for u in emps.values() if u.get("manager_id")})
        names = {str(u["_id"]): u["name"] async for u in db.users.find({"_id": {"$in": [crm.to_oid(i) for i in mgr_ids]}}, {"name": 1})}
        sup_names = {e: names.get(u.get("manager_id"), "No supervisor") for e, u in emps.items()}
    groups: dict = defaultdict(lambda: {**{c: 0 for c in VISIT_COLS}, "urgent": 0, "total": 0, "demo": False})
    for m in ms:
        if group_by == "customer":
            key = f"{m['customer_name']} — {m.get('site_name') or ''}".rstrip(" —")
        elif group_by == "supervisor":
            key = sup_names.get(m.get("employee_id"), "Unassigned")
        else:
            key = m.get("employee_name") or "Unassigned"
        g = groups[key]
        g[m["status"]] = g.get(m["status"], 0) + 1
        g["total"] += 1
        g["urgent"] += m["priority"] == "urgent" and m["status"] != "cancelled"
        g["demo"] = g["demo"] or bool(m.get("is_demo"))
    label = {"employee": "Employee", "customer": "Customer / location", "supervisor": "Supervisor"}[group_by]
    rows = [{"group": k, **v} for k, v in sorted(groups.items())]
    totals = {c: sum(r[c] for r in rows) for c in [*VISIT_COLS, "urgent", "total"]}
    return {"group_by": group_by, "columns": [["group", label]] + [[c, crm.MEETING_STATUSES.get(c, c.replace("_", " ").capitalize())] for c in VISIT_COLS] + [["urgent", "Urgent"], ["total", "Total"]],
            "rows": rows, "totals": totals}


async def follow_ups(ctx: Ctx, d0: str, d1: str, f: dict) -> dict:
    users = await webscope.people(ctx, **{**f, "roles": None})
    ids = [str(u["_id"]) for u in users] + ([ctx.user_id] if not webscope.narrowed(**f) else [])
    now = utcnow()
    rows = []
    async for x in db.follow_ups.find({"company_id": ctx.company_id, "responsible_id": {"$in": ids}, "date": {"$gte": d0, "$lte": d1}}).sort("due_at", 1):
        o = crm.follow_up_out(x, ctx.company.timezone, now)
        rows.append({"date": o["date"], "time": o["time"], "customer": o["customer"]["name"], "responsible": o["responsible"]["name"],
                     "status_label": o["status_label"], "status": o["status"], "overdue": o["overdue"], "remarks": o["remarks"], "demo": o["is_demo"]})
    totals = {"total": len(rows), **{s: sum(1 for r in rows if r["status"] == s) for s in ("open", "in_progress", "done", "cancelled")},
              "overdue": sum(1 for r in rows if r["overdue"])}
    return {"columns": [["date", "Date"], ["time", "Time"], ["customer", "Customer"], ["responsible", "Responsible"], ["status_label", "Status"],
                        ["overdue", "Overdue"], ["remarks", "Remarks"]], "rows": rows, "totals": totals}


async def travel(ctx: Ctx, d0: str, d1: str, f: dict) -> dict:
    """km from real GPS (sample routes excluded), time on site from visit arrival/departure, stops detected from GPS."""
    users = await webscope.people(ctx, **f)
    by_id = {str(u["_id"]): u for u in users}
    s = tr.settings_for(ctx.company)
    pts: dict = defaultdict(list)
    async for p in db.location_points.find({"user_id": {"$in": list(by_id)}, "date": {"$gte": d0, "$lte": d1}, "is_sample": {"$ne": True}},
                                           {"point": 0}).sort("recorded_at", 1):
        pts[(p["user_id"], p["date"])].append(p)
    site_min: dict = defaultdict(int)
    for m in await meetings_in(ctx, d0, d1, f, {"arrival": {"$ne": None}, "departure": {"$ne": None}}):
        a, b = m["arrival"].get("at"), m["departure"].get("at")
        if a and b:
            site_min[(m["employee_id"], m["date"])] += max(0, int((b - a).total_seconds() // 60))
    rows = []
    for key in sorted(set(pts) | set(site_min), key=lambda k: (k[1], by_id.get(k[0], {}).get("name", ""))):
        if key[0] not in by_id:
            continue
        sm = tr.summarize(pts[key], s) if pts.get(key) else {"distance_km": 0.0, "stops": []}
        u = by_id[key[0]]
        rows.append({"date": key[1], "employee": u["name"], "km": sm["distance_km"], "site_minutes": site_min.get(key, 0),
                     "time_on_site": tr.hours_label(site_min.get(key, 0)), "stops": len(sm["stops"]), "demo": bool(u.get("is_demo"))})
    totals = {"km": round(sum(r["km"] for r in rows), 2), "site_minutes": sum(r["site_minutes"] for r in rows), "stops": sum(r["stops"] for r in rows)}
    totals["time_on_site"] = tr.hours_label(totals["site_minutes"])
    return {"columns": [["date", "Date"], ["employee", "Employee"], ["km", "km (GPS)"], ["time_on_site", "Time on site"], ["stops", "Stops"]],
            "rows": rows, "totals": totals}


async def km_total(ctx: Ctx, ids: list[str], d0: str, d1: str) -> float:
    s = tr.settings_for(ctx.company)
    pts: dict = defaultdict(list)
    async for p in db.location_points.find({"user_id": {"$in": ids}, "date": {"$gte": d0, "$lte": d1}, "is_sample": {"$ne": True}},
                                           {"lat": 1, "lng": 1, "accuracy": 1, "recorded_at": 1, "user_id": 1, "date": 1}).sort("recorded_at", 1):
        pts[(p["user_id"], p["date"])].append(p)
    return round(sum(tr.summarize(v, s)["distance_km"] for v in pts.values()), 2)


# ---------------- Exports ----------------
def _cell(v):
    if isinstance(v, bool):
        return "Yes" if v else ""
    return "" if v is None else v


def header_lines(ctx: Ctx, title: str, d0: str, d1: str) -> list[str]:
    now = utcnow()
    return [f"{ctx.company.name} — {title}", f"Range: {d0} to {d1}",
            f"Generated {geo.local_date(ctx.company.timezone, now)} {geo.hhmm(ctx.company.timezone, now)} by {ctx.user.name}"]


def to_xlsx(ctx: Ctx, title: str, d0: str, d1: str, rep: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    for line in header_lines(ctx, title, d0, d1):
        ws.append([line])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    cols = rep["columns"]
    ws.append([c[1] for c in cols] + ["Demo"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for r in rep["rows"]:
        ws.append([_cell(r.get(k)) for k, _ in cols] + ["Demo" if r.get("demo") else ""])
    ws.append([])
    ws.append(["Totals"] + [f"{k.replace('_', ' ')}: {v}" for k, v in rep["totals"].items()])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(ctx: Ctx, title: str, d0: str, d1: str, rep: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24, title=title)
    st = getSampleStyleSheet()
    small = st["BodyText"].clone("small", fontSize=7, leading=9)
    lines = header_lines(ctx, title, d0, d1)
    story = [Paragraph(lines[0], st["Title"]), Paragraph(lines[1], st["Normal"]), Paragraph(lines[2], st["Normal"]), Spacer(1, 8)]
    cols = rep["columns"]
    data = [[Paragraph(f"<b>{c[1]}</b>", small) for c in cols] + [Paragraph("<b>Demo</b>", small)]]
    for r in rep["rows"]:
        data.append([Paragraph(str(_cell(r.get(k))).replace("&", "&amp;").replace("<", "&lt;"), small) for k, _ in cols] + [Paragraph("Demo" if r.get("demo") else "", small)])
    t = LongTable(data, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF0")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [t, Spacer(1, 8), Paragraph("Totals: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in rep["totals"].items()), st["Normal"])]
    doc.build(story)
    return buf.getvalue()


def stamp(d: datetime) -> str:
    return (d + timedelta(0)).strftime("%Y%m%d-%H%M")
