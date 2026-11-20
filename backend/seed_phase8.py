"""Phase 8 rolling demo seed (all labelled Demo): holidays, leave, Installation task type + form, expenses,
and a tomorrow imbalance in the North team (Rahul many visits near Pooja) for JRN-265."""
import logging
from datetime import date as date_cls, timedelta

from core.db import db
from core.models import Company, utcnow
from seed_crm import SEED_KEY, marker, meeting_doc
from services import geo, hr
from services import tracking as tr

log = logging.getLogger("seed_phase8")
NATIONAL = [("01-26", "Republic Day"), ("08-15", "Independence Day"), ("10-02", "Gandhi Jayanti"), ("12-25", "Christmas")]
LAJPAT = [  # South Delhi cluster near Pooja's day
    ("Lajpat Nagar Electronics (Demo)", "Lajpat Nagar II", "Central Market, Lajpat Nagar II, New Delhi", 28.5677, 77.2433),
    ("Defence Colony Dental (Demo)", "Defence Colony", "A Block Market, Defence Colony, New Delhi", 28.5733, 77.2310),
    ("Amar Colony Traders (Demo)", "Amar Colony", "Amar Colony Market, Lajpat Nagar IV, New Delhi", 28.5640, 77.2430),
    ("Kailash Colony Pharma (Demo)", "Kailash Colony", "Kailash Colony Market, New Delhi", 28.5545, 77.2420),
    ("Andrews Ganj Hardware (Demo)", "Andrews Ganj", "Andrews Ganj Market, New Delhi", 28.5660, 77.2290),
    ("Jangpura Auto Parts (Demo)", "Jangpura Extension", "Eden Hospital Rd, Jangpura Extn, New Delhi", 28.5800, 77.2440),
    ("Moolchand Diagnostics (Demo)", "Moolchand", "Ring Rd, Lajpat Nagar III, New Delhi", 28.5700, 77.2350),
]
INSTALL_FIELDS = [
    {"id": "serial", "label": "Unit serial number", "type": "short_text", "required": True, "options": []},
    {"id": "units", "label": "Units installed", "type": "number", "required": True, "options": []},
    {"id": "kind", "label": "Installation type", "type": "dropdown", "required": True, "options": ["New", "Replacement", "Upgrade"]},
    {"id": "checks", "label": "Checks done", "type": "multi_select", "required": False, "options": ["Power", "Network", "Calibration", "Safety"]},
    {"id": "demo", "label": "Customer demo given", "type": "checkbox", "required": False, "options": []},
    {"id": "warranty", "label": "Warranty start", "type": "date", "required": False, "options": []},
    {"id": "notes", "label": "Site notes", "type": "long_text", "required": False, "options": []},
    {"id": "photo", "label": "Installed unit photo", "type": "photo", "required": False, "options": []},
    {"id": "sign", "label": "Customer signature", "type": "signature", "required": True, "options": []},
]


def upcoming_holidays(today: date_cls, n: int = 2) -> list[tuple[str, str]]:
    out = []
    for y in (today.year, today.year + 1):
        for md, name in NATIONAL:
            d = date_cls.fromisoformat(f"{y}-{md}")
            if d > today:
                out.append((d.isoformat(), name))
    return out[:n]


async def seed_phase8() -> None:
    cdoc = await db.companies.find_one({"seed_key": SEED_KEY})
    if not cdoc:
        return
    company = Company.from_mongo(cdoc)
    cid, tz = company.id, company.timezone
    today = geo.local_date(tz, utcnow())
    if not await marker(f"{SEED_KEY}:p8:{today}"):
        return
    users = {u["name"]: u async for u in db.users.find({"company_id": cid, "is_demo": {"$ne": False}})}
    need = ("Amit Kumar", "Pooja Verma", "Rahul Yadav", "Kavya Deshmukh", "Vignesh Rao", "Siddharth Joshi")
    if any(n not in users for n in need):
        return
    d0 = date_cls.fromisoformat(today)
    now = utcnow()
    # holidays (rolling: always the next 2 national holidays)
    await db.holidays.delete_many({"company_id": cid, "is_demo": True})
    await db.holidays.insert_many([{"company_id": cid, "name": f"{n} (Demo)", "date": d, "branch_ids": [], "is_demo": True, "created_at": now}
                                   for d, n in upcoming_holidays(d0)])
    await hr.ensure_leave_types(cid)
    # leave: wipe demo rows and re-create relative to today
    await db.leave_requests.delete_many({"company_id": cid, "is_demo": True})

    def lv(name, key, tname, a, b, days, status, reason, half=None):
        u = users[name]
        return {"company_id": cid, "user_id": str(u["_id"]), "user_name": u["name"], "type_key": key, "type_name": tname,
                "from": a.isoformat(), "to": b.isoformat(), "half_day": half, "days": days, "reason": reason, "status": status,
                "decided_by": None, "comment": "", "is_demo": True, "created_at": now}
    wk = d0 - timedelta(days=d0.weekday())
    await db.leave_requests.insert_many([
        lv("Kavya Deshmukh", "casual", "Casual", wk - timedelta(days=14), wk - timedelta(days=13), 2.0, "approved", "Family function (Demo)"),
        lv("Vignesh Rao", "sick", "Sick", wk - timedelta(days=5), wk - timedelta(days=5), 1.0, "approved", "Fever (Demo)"),
        lv("Amit Kumar", "earned", "Earned", wk - timedelta(days=21), wk - timedelta(days=21), 0.5, "approved", "Bank work (Demo)", "second"),
        lv("Pooja Verma", "casual", "Casual", wk + timedelta(days=9), wk + timedelta(days=10), 2.0, "pending", "Sister's wedding (Demo)"),
        lv("Siddharth Joshi", "sick", "Sick", wk + timedelta(days=8), wk + timedelta(days=8), 1.0, "pending", "Doctor's appointment (Demo)"),
    ])
    # Installation task type + form
    from routers.hr import ensure_task_types
    await ensure_task_types(cid)
    form = await db.forms.find_one({"company_id": cid, "is_demo": True})
    if not form:
        form = {"company_id": cid, "name": "Installation checklist (Demo)", "current_version": 1, "is_demo": True,
                "versions": [{"version": 1, "fields": INSTALL_FIELDS, "at": now}], "created_at": now}
        form["_id"] = (await db.forms.insert_one(form)).inserted_id
    tt = await db.task_types.find_one({"company_id": cid, "name": "Installation (Demo)"})
    if not tt:
        tt = {"company_id": cid, "name": "Installation (Demo)", "colour": "#B45309", "default_duration": 60, "form_id": str(form["_id"]),
              "active": True, "is_default": False, "is_demo": True, "created_at": now}
        tt["_id"] = (await db.task_types.insert_one(tt)).inserted_id
    first = await db.meetings.find_one({"employee_id": str(users["Amit Kumar"]["_id"]), "date": today, "is_demo": True, "status": "planned"},
                                       sort=[("start_at", 1)])
    if first:
        await db.meetings.update_one({"_id": first["_id"]}, {"$set": {"task_type_id": str(tt["_id"]), "purpose": "Installation (Demo)"}})
    # expenses (relative to today)
    await db.expenses.delete_many({"company_id": cid, "is_demo": True})
    s = tr.settings_for(company)

    def ex(name, typ, days_ago, amount, status, **kw):
        u = users[name]
        lim = (s["expense_limits"] or {}).get(typ)
        doc = {"company_id": cid, "user_id": str(u["_id"]), "user_name": u["name"], "type": typ, "date": (d0 - timedelta(days=days_ago)).isoformat(),
               "amount": amount, "status": status, "notes": "Demo claim", "is_demo": True, "created_at": now, "limit": lim,
               "over_limit": bool(lim is not None and amount > lim), "receipt_file_id": None}
        if status in ("approved", "paid"):
            doc.update({"approved_amount": amount, "decided_by": {"id": u.get("manager_id"), "name": "Arjun Singh"}})
        doc.update(kw)
        return doc
    await db.expenses.insert_many([
        ex("Amit Kumar", "Food", 1, 350.0, "submitted"),
        ex("Amit Kumar", "Fuel", 3, 1800.0, "approved"),
        ex("Amit Kumar", "Travel allowance", 6, 248.0, "paid", km=62.0, rate=4.0, travel_mode="two_wheeler", paid_ref="NEFT-DEMO-2211",
           paid_date=(d0 - timedelta(days=2)).isoformat()),
        ex("Pooja Verma", "Parking/Toll", 2, 120.0, "submitted"),
        ex("Rahul Yadav", "Lodging", 4, 2600.0, "rejected", comment="Not pre-approved (Demo)"),
    ])
    # tomorrow imbalance: Rahul 7 visits in Lajpat Nagar cluster, Pooja 2 nearby
    rahul, pooja = users["Rahul Yadav"], users["Pooja Verma"]
    for u, hb in ((rahul, (28.7360, 77.1130, "Rohini Sector 9, New Delhi (Demo)")), (pooja, (28.5690, 77.2400, "Lajpat Nagar IV, New Delhi (Demo)"))):
        if not u.get("home_base"):
            u["home_base"] = {"lat": hb[0], "lng": hb[1], "address": hb[2]}
            await db.users.update_one({"_id": u["_id"]}, {"$set": {"home_base": u["home_base"]}})
    radius = s["geofence_radius_m"]
    custs = []
    for i, (name, sname, addr, lat, lng) in enumerate(LAJPAT):
        c = await db.customers.find_one({"company_id": cid, "name": name})
        if not c:
            owner = pooja if i < 2 else rahul
            c = {"company_id": cid, "name": name, "name_lower": name.lower(), "category": "Retail", "status": "active", "tags": ["demo"],
                 "notes": "Demo customer. Contact details are fictitious.", "assigned_employee_id": str(owner["_id"]),
                 "assigned_supervisor_id": owner.get("manager_id"), "region_id": (owner.get("region_ids") or [None])[0],
                 "sites": [{"id": f"demo-p8-site-{i + 1}", "name": sname, "address": addr, "lat": lat, "lng": lng, "radius_m": radius}],
                 "contacts": [{"id": f"demo-p8-contact-{i + 1}", "name": "Store Manager", "designation": "Manager", "phone": "+91 98100 0000" + str(i),
                               "email": ""}], "is_demo": True, "created_by": None, "created_at": now, "updated_at": now}
            c["_id"] = (await db.customers.insert_one(c)).inserted_id
        custs.append(c)
    tomorrow = (d0 + timedelta(days=1)).isoformat()
    await db.meetings.delete_many({"company_id": cid, "p8_imbalance": True, "date": {"$lt": today}, "status": "planned"})
    if not await db.meetings.count_documents({"company_id": cid, "p8_imbalance": True, "date": tomorrow}):
        default_tt = await ensure_task_types(cid)
        docs = []
        times = ["09:30", "10:30", "11:30", "12:30", "14:30", "15:30", "16:30"]
        for i in range(7):
            docs.append(meeting_doc(company, custs[i], rahul, tomorrow, times[i], 40, "medium", "Regular visit"))
        docs.append(meeting_doc(company, custs[0], pooja, tomorrow, "10:00", 40, "medium", "Regular visit"))
        docs.append(meeting_doc(company, custs[1], pooja, tomorrow, "15:00", 40, "medium", "Regular visit"))
        for dct in docs:
            dct.update({"p8_imbalance": True, "task_type_id": default_tt})
        await db.meetings.insert_many(docs)
    log.info("Phase 8 demo seed refreshed for %s", today)
