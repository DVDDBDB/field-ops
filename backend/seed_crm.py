"""Phase 3 demo seed (all labelled "Demo"): 15 customers at real Indian business addresses (approximate
coordinates, fictitious contacts), past-week completed visits with reports, today's and tomorrow's
meetings (refreshed daily) and follow-ups including one overdue for Siddharth."""
import logging
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from core.db import db
from core.models import Company, utcnow
from services import crm, geo
from services import tracking as tr

SEED_KEY = "acme-demo"
SID, LAK, AMIT, KAV, ADITI, VIG = ("siddharth.joshi@acme-demo.in", "lakshmi.s@acme-demo.in", "amit.kumar@acme-demo.in",
                                    "kavya.deshmukh@acme-demo.in", "aditi.kulkarni@acme-demo.in", "vignesh.rao@acme-demo.in")
# (name, category, status, tags, employee, site name, address, lat, lng, contact (name, designation, phone, email))
CUSTOMERS = [
    ("Shree Ganesh Electronics", "Retail", "active", ["mumbai", "key-account"], SID, "Phoenix Marketcity store",
     "Shop G-12, Phoenix Marketcity, LBS Marg, Kurla West, Mumbai 400070", 19.0866, 72.8890,
     ("Rajesh Gupta", "Store Manager", "+919820011001", "rajesh@shreeganesh.example")),
    ("Western Pharma Distributors", "Distributor", "active", ["mumbai", "pharma"], SID, "Marol warehouse",
     "Road No. 7, MIDC Marol, Andheri East, Mumbai 400093", 19.1197, 72.8780,
     ("Farida Khan", "Purchase Head", "+919820011002", "farida@westernpharma.example")),
    ("BKC Corporate Services LLP", "Corporate", "lead", ["mumbai", "new"], SID, "Maker Maxity office",
     "Maker Maxity, Bandra Kurla Complex, Bandra East, Mumbai 400051", 19.0634, 72.8650,
     ("Neha Bhatia", "Admin Manager", "+919820011003", "neha@bkccorp.example")),
    ("Deccan Agro Traders", "Distributor", "active", ["pune", "agri"], KAV, "Market Yard godown",
     "Gultekdi Market Yard, Pune 411037", 18.4880, 73.8640,
     ("Sanjay Jadhav", "Owner", "+919822011004", "sanjay@deccanagro.example")),
    ("Hinjewadi Tech Park Facilities", "Corporate", "active", ["pune", "it-park"], KAV, "Phase 1 campus",
     "Rajiv Gandhi Infotech Park, Phase 1, Hinjewadi, Pune 411057", 18.5912, 73.7389,
     ("Prakash Shinde", "Facilities Lead", "+919822011005", "prakash@hinjewaditp.example")),
    ("Ruby Care Clinic Supplies", "Healthcare", "active", ["pune", "hospital"], ADITI, "Sassoon Road store",
     "Sassoon Road, near Ruby Hall Clinic, Pune 411001", 18.5326, 73.8770,
     ("Dr. Anjali Kulkarni", "Procurement", "+919822011006", "anjali@rubycare.example")),
    ("Shivajinagar Ward Office", "Government", "on_hold", ["pune", "tender"], ADITI, "Ward office",
     "PMC Bhavan, Shivajinagar, Pune 411005", 18.5236, 73.8540,
     ("Mahesh Pawar", "Section Officer", "+919822011007", "")),
    ("Garuda Retail Mart", "Retail", "active", ["bengaluru", "mall"], LAK, "Garuda Mall outlet",
     "Garuda Mall, Magrath Road, Ashok Nagar, Bengaluru 560025", 12.9702, 77.6099,
     ("Suresh Hegde", "Outlet Manager", "+919845011008", "suresh@garudaretail.example")),
    ("Airport Road Health Partners", "Healthcare", "active", ["bengaluru", "hospital"], LAK, "HAL Airport Road",
     "98 HAL Old Airport Road, Kodihalli, Bengaluru 560017", 12.9592, 77.6481,
     ("Kavitha Rao", "Pharmacy Head", "+919845011009", "kavitha@arhealth.example")),
    ("Koramangala Distributors", "Distributor", "lead", ["bengaluru", "new"], LAK, "80 Feet Road depot",
     "80 Feet Road, Koramangala 4th Block, Bengaluru 560034", 12.9352, 77.6245,
     ("Imran Pasha", "Partner", "+919845011010", "imran@kdist.example")),
    ("Pondy Bazaar Silks & Textiles", "Retail", "active", ["chennai", "textiles"], VIG, "T. Nagar showroom",
     "Pondy Bazaar, Thyagaraya Nagar, Chennai 600017", 13.0418, 80.2341,
     ("Lalitha Venkatesh", "Owner", "+919841011011", "lalitha@pondysilks.example")),
    ("Guindy Industrial Supplies", "Distributor", "inactive", ["chennai", "industrial"], VIG, "SIDCO estate unit",
     "SIDCO Industrial Estate, Guindy, Chennai 600032", 13.0108, 80.2120,
     ("Murali Krishnan", "Manager", "+919841011012", "murali@guindyind.example")),
    ("Connaught Place Opticals", "Retail", "active", ["delhi", "key-account"], AMIT, "N-Block store",
     "N-Block, Connaught Place, New Delhi 110001", 28.6328, 77.2197,
     ("Harpreet Sethi", "Owner", "+919811011013", "harpreet@cpopticals.example")),
    ("Nehru Place IT Distributors", "Distributor", "active", ["delhi", "it"], AMIT, "Nehru Place office",
     "Nehru Place, New Delhi 110019", 28.5494, 77.2519,
     ("Vivek Malhotra", "Sales Director", "+919811011014", "vivek@npit.example")),
    ("Ansari Nagar Medical Stores", "Healthcare", "lead", ["delhi", "hospital"], AMIT, "Ansari Nagar outlet",
     "Ansari Nagar East, near AIIMS, New Delhi 110029", 28.5672, 77.2100,
     ("Rekha Sharma", "Proprietor", "+919811011015", "")),
]
# employee -> [(customer index within their list, priority, purpose, duration)]
TODAY = {
    SID: [(0, "high", "Quarterly stock review", 45), (1, "medium", "Collect pending order", 30), (2, "urgent", "Service proposal", 60)],
    LAK: [(0, "high", "New range demo", 45), (1, "medium", "Payment follow-up", 30)],
    AMIT: [(0, "medium", "Display refresh", 30), (1, "high", "Annual contract renewal", 45)],
    KAV: [(0, "low", "Relationship visit", 30)],
    VIG: [(0, "medium", "Festive season order", 45)],
}
TOMORROW = {
    SID: [(1, "medium", "Delivery confirmation", 30), (0, "low", "Merchandising check", 30)],
    LAK: [(2, "high", "First meeting with partner", 45)],
    AMIT: [(2, "urgent", "Introductory pitch", 45), (1, "medium", "Invoice reconciliation", 30)],
    KAV: [(1, "medium", "Facilities walkthrough", 45)],
    VIG: [(0, "low", "Collect feedback", 30)],
}
PAST_REPORTS = [
    ("order_placed", "Met the store manager and reviewed sell-through. Order placed for 40 units.", "Checked display and stock.", "Wants faster delivery."),
    ("interested", "Presented the new catalogue. Customer is interested in the premium range.", "Shared price list.", "Needs samples next week."),
    ("issue_resolved", "Billing mismatch from last month explained and corrected.", "Reconciled 3 invoices.", "None."),
    ("not_interested", "Customer is happy with the current supplier for now.", "Introduced our service plans.", "Revisit next quarter."),
]
log = logging.getLogger(__name__)


async def marker(key: str) -> bool:
    """True the first time a key is claimed."""
    try:
        await db.seed_markers.insert_one({"key": key, "at": utcnow()})
        return True
    except DuplicateKeyError:
        return False


def slots_for_today(tz: str, count: int) -> list[str]:
    now = utcnow()
    start, _ = geo.day_bounds(tz, geo.local_date(tz, now))
    mins_now = int((now - start).total_seconds() // 60) + 30
    first = max(10 * 60, ((mins_now + 29) // 30) * 30)
    out = []
    for i in range(count):
        m = min(first + i * 90, 23 * 60 + 10 + i * 15)
        out.append(f"{m // 60:02d}:{m % 60:02d}")
    return out


def meeting_doc(company: Company, cust: dict, emp: dict, date: str, hhmm: str, duration: int, priority: str, purpose: str) -> dict:
    tz = company.timezone
    start, _ = geo.day_bounds(tz, date)
    t = geo.parse_hhmm(hhmm)
    start = start + timedelta(hours=t.hour, minutes=t.minute)
    site, contact = cust["sites"][0], (cust.get("contacts") or [None])[0]
    now = utcnow()
    return {
        "company_id": company.id, "customer_id": str(cust["_id"]), "customer_name": cust["name"], "site_id": site["id"],
        "site_name": site["name"], "address": site["address"], "lat": site["lat"], "lng": site["lng"],
        "radius_m": site["radius_m"], "contact": crm.contact_out(contact) if contact else None, "purpose": purpose,
        "priority": priority, "status": "planned", "date": date, "start_time": hhmm, "start_at": start,
        "end_at": start + timedelta(minutes=duration), "duration_min": duration, "timing": "flexible",
        "employee_id": str(emp["_id"]), "employee_name": emp["name"], "sequence": None, "eta_at": None,
        "recurrence_id": None, "carried_from_id": None,
        "history": [crm.hist("created", "Scheduled (Demo)", None, now)], "is_demo": True, "created_by": None,
        "created_at": now, "updated_at": now,
    }


def complete(m: dict, i: int) -> dict:
    outcome, notes, work, req = PAST_REPORTS[i % len(PAST_REPORTS)]
    arr = m["start_at"] + timedelta(minutes=4)
    dep = arr + timedelta(minutes=m["duration_min"] - 5)
    actor = {"id": m["employee_id"], "name": m["employee_name"], "role": "field_employee"}
    mins = int((dep - arr).total_seconds() // 60)
    m.update({
        "status": "completed",
        "arrival": {"at": arr, "lat": m["lat"] + 0.0003, "lng": m["lng"] + 0.0002, "accuracy": 12, "distance_m": 39,
                    "within_radius": True, "flag": None, "reason": None, "is_mock": False, "synced_later": False},
        "departure": {"at": dep, "lat": m["lat"], "lng": m["lng"], "distance_m": 10, "time_on_site_min": mins,
                      "auto": False, "synced_later": False},
        "report": {"notes": notes, "work_completed": work, "requirements": req, "outcome": outcome,
                   "submitted_at": dep, "submitted_by": actor, "synced_later": False},
    })
    m["history"] += [crm.hist("arrived", "Arrived 39 m from site", actor, arr),
                     crm.hist("departed", f"Departed · {tr.hours_label(mins)} on site", actor, dep),
                     crm.hist("report", f"Report submitted · {crm.OUTCOMES[outcome]}", actor, dep)]
    return m


async def seed_crm() -> None:
    cdoc = await db.companies.find_one({"seed_key": SEED_KEY})
    if not cdoc:
        return
    company = Company.from_mongo(cdoc)
    tz = company.timezone
    users = {u["email"]: u async for u in db.users.find({"company_id": company.id})}
    if any(e not in users for e in (SID, LAK, AMIT, KAV, ADITI, VIG)):
        return
    if await marker(f"{SEED_KEY}:crm:customers"):
        now = utcnow()
        radius = tr.settings_for(company)["geofence_radius_m"]
        for i, (name, cat, status, tags, email, sname, addr, lat, lng, ct) in enumerate(CUSTOMERS):
            emp = users[email]
            await db.customers.insert_one({
                "company_id": company.id, "name": name, "name_lower": name.lower(), "category": cat, "status": status,
                "tags": tags, "notes": "Demo customer. Contact details are fictitious.", "assigned_employee_id": str(emp["_id"]),
                "assigned_supervisor_id": emp.get("manager_id"), "region_id": (emp.get("region_ids") or [None])[0],
                "sites": [{"id": f"demo-site-{i + 1}", "name": sname, "address": addr, "lat": lat, "lng": lng, "radius_m": radius}],
                "contacts": [{"id": f"demo-contact-{i + 1}", "name": ct[0], "designation": ct[1], "phone": ct[2], "email": ct[3]}],
                "is_demo": True, "created_by": None, "created_at": now, "updated_at": now,
            })
    custs: dict[str, list[dict]] = {}
    async for c in db.customers.find({"company_id": company.id, "is_demo": True}).sort("name_lower", 1):
        custs.setdefault(c["assigned_employee_id"], []).append(c)
    by_emp = {e: custs.get(str(users[e]["_id"]), []) for e in TODAY}
    by_emp[ADITI] = custs.get(str(users[ADITI]["_id"]), [])
    order = {name: i for i, name in enumerate(c[0] for c in CUSTOMERS)}
    for k in by_emp:
        by_emp[k].sort(key=lambda c: order.get(c["name"], 99))

    today = geo.local_date(tz, utcnow())
    from datetime import date as date_cls
    d0 = date_cls.fromisoformat(today)
    # past week: completed visits with reports (working days only)
    n = 0
    for back in range(7, 0, -1):
        d = d0 - timedelta(days=back)
        # separate "past" marker: a day seeded earlier as today/tomorrow still gets its completed visits (rolling demo)
        if d.weekday() == 6 or not await marker(f"{SEED_KEY}:crm:past:{d.isoformat()}"):
            continue
        for j, (email, lst) in enumerate(by_emp.items()):
            if not lst or (back + j) % 2:
                continue
            c = lst[(back + j) % len(lst)]
            m = meeting_doc(company, c, users[email], d.isoformat(), ["10:30", "12:00", "15:00"][back % 3], 40, "medium", "Regular visit")
            await db.meetings.insert_one(complete(m, n))
            n += 1
    # today + tomorrow (planned, flexible)
    for day_off, plan in ((0, TODAY), (1, TOMORROW)):
        d = (d0 + timedelta(days=day_off)).isoformat()
        if not await marker(f"{SEED_KEY}:crm:day:{d}"):
            continue
        for email, rows in plan.items():
            lst = by_emp.get(email) or []
            times = slots_for_today(tz, len(rows)) if day_off == 0 else ["10:00", "12:30", "15:30"][: len(rows)]
            for (idx, prio, purpose, dur), hhmm in zip(rows, times):
                if lst:
                    await db.meetings.insert_one(meeting_doc(company, lst[idx % len(lst)], users[email], d, hhmm, dur, prio, purpose))
    # follow-ups: one overdue for Siddharth, one upcoming for Lakshmi
    if await marker(f"{SEED_KEY}:crm:follow-ups"):
        now = utcnow()
        for email, days, hhmm, remarks in ((SID, -2, "11:00", "Share revised quote for the 40-unit order"),
                                           (LAK, 3, "15:00", "Bring samples of the premium range")):
            emp = users[email]
            past = await db.meetings.find_one({"employee_id": str(emp["_id"]), "status": "completed", "is_demo": True},
                                              sort=[("start_at", -1)])
            c = by_emp[email][0]
            d = (d0 + timedelta(days=days)).isoformat()
            start, _ = geo.day_bounds(tz, d)
            t = geo.parse_hhmm(hhmm)
            await db.follow_ups.insert_one({
                "company_id": company.id, "customer_id": past["customer_id"] if past else str(c["_id"]),
                "customer_name": past["customer_name"] if past else c["name"],
                "meeting_id": str(past["_id"]) if past else None, "due_at": start + timedelta(hours=t.hour, minutes=t.minute),
                "date": d, "time": hhmm, "remarks": remarks, "responsible_id": str(emp["_id"]),
                "responsible_name": emp["name"], "status": "open", "created_by": None, "is_demo": True,
                "created_at": now, "updated_at": now})
    if await marker(f"{SEED_KEY}:crm:fu-roll:{today}"):
        await roll_follow_ups(company, d0)
    log.info("CRM demo seed checked for %s", today)


async def roll_follow_ups(company: Company, d0) -> None:
    """Rolling demo: Siddharth always has an overdue follow-up (2 days ago), Lakshmi an upcoming one (+3 days)."""
    tz = company.timezone
    for remarks, days in (("Share revised quote for the 40-unit order", -2), ("Bring samples of the premium range", 3)):
        f = await db.follow_ups.find_one({"company_id": company.id, "is_demo": True, "remarks": remarks})
        if not f:
            continue
        d = (d0 + timedelta(days=days)).isoformat()
        start, _ = geo.day_bounds(tz, d)
        t = geo.parse_hhmm(f.get("time") or "11:00")
        await db.follow_ups.update_one({"_id": f["_id"]}, {"$set": {
            "date": d, "due_at": start + timedelta(hours=t.hour, minutes=t.minute), "status": "open",
            "planned_meeting_id": None, "updated_at": utcnow()}})


# ---------------- Phase 4: planning demo for Siddharth (Mumbai) ----------------
P4_CUSTOMERS = [
    ("Andheri Auto Parts", "Retail", "active", ["mumbai"], "Lokhandwala shop", "Lokhandwala Complex, Andheri West, Mumbai 400053", 19.1418, 72.8264,
     ("Vikram Shetty", "Owner", "+919820011016", "")),
    ("Powai Lake Clinics", "Healthcare", "active", ["mumbai", "hospital"], "Hiranandani clinic", "Hiranandani Gardens, Powai, Mumbai 400076", 19.1176, 72.9060,
     ("Dr. Meera Iyer", "Director", "+919820011017", "")),
    ("Dadar Wholesale Mart", "Distributor", "active", ["mumbai"], "Dadar West depot", "Ranade Road, Dadar West, Mumbai 400028", 19.0178, 72.8478,
     ("Sunil Patil", "Manager", "+919820011018", "")),
    ("Kamala Mills Offices", "Corporate", "lead", ["mumbai", "new"], "Kamala Mills compound", "Kamala Mills, Lower Parel, Mumbai 400013", 18.9986, 72.8270,
     ("Ritu Malhotra", "Admin Head", "+919820011019", "")),
]
# (customer name, start, duration, priority, timing, purpose) — deliberately scrambled times
P4_TOMORROW = [
    ("Kamala Mills Offices", "10:00", 30, "medium", "flexible", "Intro meeting"),
    ("Andheri Auto Parts", "10:30", 30, "low", "flexible", "Stock check"),
    ("Dadar Wholesale Mart", "11:00", 45, "high", "flexible", "Bulk order discussion"),
    ("Powai Lake Clinics", "12:00", 45, "medium", "fixed", "Fixed appointment with director"),
    ("BKC Corporate Services LLP", "14:00", 30, "urgent", "flexible", "Urgent: contract questions"),
    ("Shree Ganesh Electronics", "15:00", 30, "medium", "flexible", "Display audit"),
]


async def seed_plans() -> None:
    from services import recurrence
    cdoc = await db.companies.find_one({"seed_key": SEED_KEY})
    if not cdoc:
        return
    company = Company.from_mongo(cdoc)
    tz = company.timezone
    sid = await db.users.find_one({"company_id": company.id, "email": SID})
    if not sid:
        return
    radius = tr.settings_for(company)["geofence_radius_m"]
    if await marker(f"{SEED_KEY}:p4:customers"):
        now = utcnow()
        for i, (name, cat, status, tags, sname, addr, lat, lng, ct) in enumerate(P4_CUSTOMERS):
            await db.customers.insert_one({
                "company_id": company.id, "name": name, "name_lower": name.lower(), "category": cat, "status": status, "tags": tags,
                "notes": "Demo customer. Contact details are fictitious.", "assigned_employee_id": str(sid["_id"]),
                "assigned_supervisor_id": sid.get("manager_id"), "region_id": (sid.get("region_ids") or [None])[0],
                "sites": [{"id": f"demo-site-p4-{i + 1}", "name": sname, "address": addr, "lat": lat, "lng": lng, "radius_m": radius}],
                "contacts": [{"id": f"demo-contact-p4-{i + 1}", "name": ct[0], "designation": ct[1], "phone": ct[2], "email": ct[3]}],
                "is_demo": True, "created_by": None, "created_at": now, "updated_at": now})
    custs = {c["name"]: c async for c in db.customers.find({"company_id": company.id, "assigned_employee_id": str(sid["_id"]), "is_demo": True})}
    from datetime import date as date_cls
    tomorrow = (date_cls.fromisoformat(geo.local_date(tz, utcnow())) + timedelta(days=1)).isoformat()
    if await marker(f"{SEED_KEY}:p4:day:{tomorrow}"):
        for name, hhmm, dur, prio, timing, purpose in P4_TOMORROW:
            if name in custs:
                doc = meeting_doc(company, custs[name], sid, tomorrow, hhmm, dur, prio, purpose)
                doc["timing"] = timing
                await db.meetings.insert_one(doc)
    if "Western Pharma Distributors" in custs and await marker(f"{SEED_KEY}:p4:series:{tomorrow}"):
        await reanchor_series(company, custs["Western Pharma Distributors"], sid, tomorrow)


async def reanchor_series(company: Company, cust: dict, sid: dict, tomorrow: str) -> None:
    """Rolling demo: the weekly recurring review always has an occurrence tomorrow.
    Old demo series stop; their future untouched occurrences are removed; a fresh series starts tomorrow."""
    from datetime import date as date_cls
    from services import recurrence
    tz = company.timezone
    today = geo.local_date(tz, utcnow())
    old = [s async for s in db.meeting_series.find({"company_id": company.id, "is_demo": True, "active": True})]
    for s in old:
        await db.meeting_series.update_one({"_id": s["_id"]}, {"$set": {"active": False, "until": today}})
        await db.meetings.delete_many({"recurrence_id": str(s["_id"]), "date": {"$gt": today}, "status": "planned", "is_demo": True})
    start = date_cls.fromisoformat(tomorrow)
    tmpl = meeting_doc(company, cust, sid, tomorrow, "17:00", 30, "medium", "Weekly stock review (recurring)")
    template = {k: v for k, v in tmpl.items() if k not in ("date", "start_at", "end_at", "history", "status", "created_at", "updated_at")}
    series = {"company_id": company.id, "freq": "weekly", "weekdays": [start.weekday()], "until": (start + timedelta(days=56)).isoformat(),
              "count": None, "start_date": tomorrow, "template": template, "active": True, "generated_until": None,
              "generated_count": 0, "is_demo": True, "created_by": None, "created_at": utcnow()}
    res = await db.meeting_series.insert_one(series)
    series["_id"] = res.inserted_id
    await recurrence.generate(series, tz)
