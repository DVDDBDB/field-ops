"""Phase 6 full backend regression (T1 iteration 10): web guard, structure CRUD, overview/360, visits board move/bulk,
follow-ups, attendance, reports, Excel import, settings + AI toggles, retention, audit, theme, A1 voice transcripts, A2 EOD scoping.
All created data is TEST_-prefixed and removed by id at session end. Settings/theme restored."""
import io
import os
import re
import time

import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
load_dotenv("/app/mobile/.env")
API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = "Demo@1234"
FAR = "2027-03-10"  # Wednesday, far future
FAR2 = "2027-03-11"
C = {"customers": [], "meetings": [], "users": [], "branches": [], "departments": [], "files": []}
U = {}
ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def login(email, web=False):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": PW}, headers={"X-Client": "web"} if web else {})
    assert r.status_code == 200, r.text
    d = r.json()
    return {"h": {"Authorization": "Bearer " + d["token"]}, "id": d["user"]["id"], "d": d}


@pytest.fixture(scope="session", autouse=True)
def env():
    for k, e in (("sa", "superadmin"), ("admin", "admin"), ("sneha", "sneha.patil"), ("sid", "siddharth.joshi"),
                 ("arjun", "arjun.singh"), ("kavya", "kavya.deshmukh")):
        U[k] = login(f"{e}@acme-demo.in")
    U["settings0"] = requests.get(f"{API}/tracking/settings", headers=U["sa"]["h"]).json()
    yield
    sa = U["sa"]["h"]
    s0 = U["settings0"]
    requests.put(f"{API}/tracking/settings", headers=sa, json={k: s0[k] for k in ("ai_features", "location_retention_days", "default_plan_mode", "default_travel_mode")})
    for mid in C["meetings"]:
        requests.post(f"{API}/meetings/{mid}/cancel", headers=U["sneha"]["h"], json={"reason": "TEST_ cleanup"})
    for uid in C["users"]:
        requests.patch(f"{API}/users/{uid}", headers=sa, json={"branch_id": None, "department_id": None})
        requests.post(f"{API}/users/{uid}/deactivate", headers=sa, json={})
    for bid in C["branches"]:
        requests.delete(f"{API}/org/branches/{bid}", headers=sa)
    for did in C["departments"]:
        requests.delete(f"{API}/org/departments/{did}", headers=sa)
    # hard-delete TEST customers / meetings / plans created by this run (by id)
    import asyncio
    from bson import ObjectId
    from motor.motor_asyncio import AsyncIOMotorClient
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

    async def wipe():
        if C["meetings"]:
            await db.meetings.delete_many({"_id": {"$in": [ObjectId(i) for i in C["meetings"]]}})
        if C["customers"]:
            await db.customers.delete_many({"_id": {"$in": [ObjectId(i) for i in C["customers"]]}})
        await db.plans.delete_many({"company_id": U["sa"]["d"]["company"]["id"], "date": {"$in": [FAR, FAR2]}})
        await db.users.update_many({"email": {"$in": [e + "@acme-demo.in" for e in ("superadmin", "siddharth.joshi")]}}, {"$unset": {"theme": ""}})
    asyncio.run(wipe())


def mk_customer(name="TEST_ P6 Cust", addr="TEST_ 1 Linking Road, Mumbai"):
    meta = requests.get(f"{API}/customers/meta", headers=U["sneha"]["h"]).json()
    cat = (meta.get("categories") or ["Retail"])[0]
    cat = cat["name"] if isinstance(cat, dict) else cat
    r = requests.post(f"{API}/customers", headers=U["sneha"]["h"], json={
        "name": name, "category": cat, "assigned_employee_id": U["sid"]["id"],
        "sites": [{"name": "Main", "address": addr, "lat": 19.06, "lng": 72.83}]})
    assert r.status_code == 201, r.text
    c = r.json().get("customer", r.json())
    C["customers"].append(c["id"])
    return c


def mk_meeting(cust, date=FAR, t="10:00", timing="flexible", emp="sid", priority="medium"):
    r = requests.post(f"{API}/meetings", headers=U["sneha"]["h"], json={
        "customer_id": cust["id"], "site_id": cust["sites"][0]["id"], "date": date, "start_time": t, "duration_min": 30,
        "timing": timing, "priority": priority, "employee_id": U[emp]["id"], "purpose": "TEST_ p6", "confirm_overlap": True})
    assert r.status_code == 201, r.text
    m = r.json().get("meeting", r.json())
    C["meetings"].append(m["id"])
    return m


# ---------- Web guard ----------
class TestWebGuard:
    def test_fe_web_login_blocked(self):
        r = requests.post(f"{API}/auth/login", json={"email": "siddharth.joshi@acme-demo.in", "password": PW}, headers={"X-Client": "web"})
        assert r.status_code == 403
        assert r.json()["detail"] == "The web dashboard is for managers. Please use the FieldPilot mobile app."

    def test_managers_web_ok_and_access(self):
        for e in ("superadmin", "admin", "sneha.patil"):
            u = login(f"{e}@acme-demo.in", web=True)
            a = requests.get(f"{API}/web/access", headers=u["h"]).json()
            assert a["allowed"] is True and a["message"] is None
        a = requests.get(f"{API}/web/access", headers=U["sid"]["h"]).json()
        assert a["allowed"] is False and "managers" in a["message"]

    def test_fe_blocked_on_web_and_reports(self):
        h = U["sid"]["h"]
        for p in ("web/overview", "web/visits", "web/follow-ups", "web/attendance", f"web/employees/{U['sid']['id']}/360", "reports/visits", "org/branches"):
            assert requests.get(f"{API}/{p}", headers=h).status_code == 403, p


# ---------- Branches / Departments ----------
class TestStructure:
    def test_crud_dup_delete_block_and_user_filters(self):
        sa = U["sa"]["h"]
        r = requests.post(f"{API}/org/branches", headers=sa, json={"name": "TEST_ Branch P6", "city": "Mumbai", "address": "x"})
        assert r.status_code == 201, r.text
        b = r.json(); C["branches"].append(b["id"])
        assert b["name"] == "TEST_ Branch P6" and b["city"] == "Mumbai"
        assert requests.post(f"{API}/org/branches", headers=sa, json={"name": "test_ branch p6"}).status_code == 409
        assert requests.post(f"{API}/org/branches", headers=U["sneha"]["h"], json={"name": "TEST_ X"}).status_code == 403
        assert requests.post(f"{API}/org/branches", headers=sa, json={"name": "  "}).status_code == 400
        r = requests.post(f"{API}/org/departments", headers=U["admin"]["h"], json={"name": "TEST_ Dept P6"})
        assert r.status_code == 201, r.text
        d = r.json(); C["departments"].append(d["id"])
        r = requests.patch(f"{API}/org/branches/{b['id']}", headers=sa, json={"city": "Pune"})
        assert r.status_code == 200 and r.json()["city"] == "Pune" and r.json()["name"] == "TEST_ Branch P6"
        lst = requests.get(f"{API}/org/branches", headers=U["sneha"]["h"]).json()["items"]
        assert any(x["id"] == b["id"] for x in lst)
        # user with branch/department
        email = f"test_p6_{int(time.time())}@example.com"
        r = requests.post(f"{API}/users", headers=sa, json={"name": "TEST_ P6 User", "email": email, "role": "field_employee",
                                                               "manager_id": U["sneha"]["id"], "branch_id": b["id"], "department_id": d["id"]})
        assert r.status_code in (200, 201), r.text
        nu = r.json().get("user", r.json()); C["users"].append(nu["id"])
        assert nu.get("branch_id") == b["id"] and nu.get("department_id") == d["id"]
        r = requests.get(f"{API}/users?branch_id={b['id']}", headers=sa).json()
        items = r.get("items", r.get("users", r))
        assert [x["id"] for x in items] == [nu["id"]]
        items = requests.get(f"{API}/users?department_id={d['id']}", headers=sa).json()
        items = items.get("items", items.get("users", items))
        assert [x["id"] for x in items] == [nu["id"]]
        items = requests.get(f"{API}/users?supervisor_id={U['sneha']['id']}", headers=sa).json()
        items = items.get("items", items.get("users", items))
        assert U["sid"]["id"] in [x["id"] for x in items]
        assert U["arjun"]["id"] not in [x["id"] for x in items]
        # delete blocked
        r = requests.delete(f"{API}/org/branches/{b['id']}", headers=sa)
        assert r.status_code in (400, 409) and "Move the 1 people" in r.json()["detail"]
        r = requests.patch(f"{API}/users/{nu['id']}", headers=sa, json={"branch_id": None, "department_id": None})
        assert r.status_code == 200, r.text
        assert requests.delete(f"{API}/org/branches/{b['id']}", headers=sa).status_code == 200
        assert requests.delete(f"{API}/org/branches/{b['id']}", headers=sa).status_code == 404
        assert requests.delete(f"{API}/org/departments/{d['id']}", headers=sa).status_code == 200
        C["branches"].remove(b["id"]); C["departments"].remove(d["id"])
        bad = requests.post(f"{API}/users", headers=sa, json={"name": "TEST_ bad", "email": "x" + email, "role": "field_employee",
                                                                "manager_id": U["sneha"]["id"], "branch_id": "000000000000000000000000"})
        assert bad.status_code == 400


# ---------- Overview / 360 ----------
class TestOverview:
    def test_kpis_scope_and_speed(self):
        keys = {"employees", "checked_in", "not_checked_in", "planned", "in_progress", "completed", "missed", "report_pending",
                "cancelled", "urgent", "overdue_follow_ups", "km_travelled"}
        for rng in ("today", "week", "month"):
            t = time.time()
            r = requests.get(f"{API}/web/overview?range={rng}", headers=U["admin"]["h"])
            el = time.time() - t
            assert r.status_code == 200 and el < 4, (rng, el)
            d = r.json()
            assert keys <= set(d["kpis"]) and isinstance(d["latest_exceptions"], list) and isinstance(d["plans_awaiting_approval"], list)
            assert isinstance(d["kpis"]["km_travelled"], (int, float))
        s = requests.get(f"{API}/web/overview?range=month", headers=U["sneha"]["h"]).json()["kpis"]
        a = requests.get(f"{API}/web/overview?range=month", headers=U["admin"]["h"]).json()["kpis"]
        assert s["employees"] < a["employees"]
        assert requests.get(f"{API}/web/overview?range=custom&from=2026-11-01&to=2026-11-10", headers=U["admin"]["h"]).status_code == 200
        assert requests.get(f"{API}/web/overview?range=custom&from=2026-01-01&to=2026-12-31", headers=U["admin"]["h"]).status_code == 400
        assert requests.get(f"{API}/web/overview?range=bogus", headers=U["admin"]["h"]).status_code == 400

    def test_employee_360(self):
        r = requests.get(f"{API}/web/employees/{U['sid']['id']}/360", headers=U["sneha"]["h"])
        assert r.status_code == 200, r.text
        d = r.json()
        for k in ("profile", "live", "today_plan", "recent_visits", "open_follow_ups", "attendance_30_days", "route_history_dates"):
            assert k in d
        assert d["profile"]["id"] == U["sid"]["id"] and len(d["attendance_30_days"]["rows"]) == 30
        assert requests.get(f"{API}/web/employees/{U['sid']['id']}/360", headers=U["arjun"]["h"]).status_code in (403, 404)


# ---------- Visits board ----------
class TestVisits:
    def test_board_move_bulk(self):
        cust = mk_customer()
        fixed = mk_meeting(cust, t="10:00", timing="fixed")
        flex = mk_meeting(cust, t="12:00")
        board = requests.get(f"{API}/web/visits?tab=planned&range=custom&from={FAR}&to={FAR}", headers=U["sneha"]["h"]).json()
        assert set(board["counts"]) == {"planned", "in_progress", "report_pending", "completed", "missed", "urgent", "cancelled"}
        assert {fixed["id"], flex["id"]} <= {m["id"] for m in board["items"]}
        assert requests.get(f"{API}/web/visits?tab=bogus", headers=U["sneha"]["h"]).status_code == 400
        ab = requests.get(f"{API}/web/visits?tab=planned&range=custom&from={FAR}&to={FAR}", headers=U["arjun"]["h"]).json()
        assert fixed["id"] not in {m["id"] for m in ab["items"]}
        h = U["sneha"]["h"]
        r = requests.post(f"{API}/web/visits/{fixed['id']}/move", headers=h, json={"start_time": "15:00"})
        assert r.status_code == 409 and "Fixed" in r.json()["detail"]
        r = requests.post(f"{API}/web/visits/{fixed['id']}/move", headers=h, json={"start_time": "15:00", "confirm_fixed": True})
        assert r.status_code == 200 and r.json()["start_time"] == "15:00"
        got = requests.get(f"{API}/meetings/{fixed['id']}", headers=h).json()
        assert got.get("meeting", got)["start_time"] == "15:00"
        assert requests.post(f"{API}/web/visits/{flex['id']}/move", headers=h, json={"date": "2020-01-01"}).status_code == 400
        assert requests.post(f"{API}/web/visits/{flex['id']}/move", headers=h, json={}).status_code == 400
        r = requests.post(f"{API}/web/visits/{flex['id']}/move", headers=h, json={"date": FAR2, "employee_id": U["kavya"]["id"]})
        print("MOVE reassign", r.status_code, r.text[:300])
        assert r.status_code in (200, 409)
        if r.status_code == 409:
            r = requests.post(f"{API}/web/visits/{flex['id']}/move", headers=h, json={"date": FAR2, "employee_id": U["kavya"]["id"], "assign_anyway": True})
        assert r.status_code == 200, r.text
        assert r.json()["date"] == FAR2 and r.json()["employee"]["id"] == U["kavya"]["id"]
        # bulk
        m3 = mk_meeting(cust, t="16:30")
        r = requests.post(f"{API}/web/visits/bulk-assign", headers=h, json={"meeting_ids": [m3["id"], "000000000000000000000000"], "employee_id": U["kavya"]["id"]})
        print("BULK", r.status_code, r.text[:400])
        assert r.status_code == 200
        d = r.json()
        assert re.fullmatch(r"\d+ assigned, \d+ skipped", d["message"]) and len(d["assigned"]) + len(d["skipped"]) == 2
        assert all(s["reason"] for s in d["skipped"])
        assert requests.post(f"{API}/web/visits/bulk-assign", headers=h, json={"meeting_ids": [], "employee_id": U["kavya"]["id"]}).status_code == 400


# ---------- Follow-ups / Attendance ----------
class TestFollowUpsAttendance:
    def test_follow_ups_and_past_reschedule(self):
        d = requests.get(f"{API}/web/follow-ups?range=month", headers=U["sneha"]["h"]).json()
        assert "items" in d
        op = next((f for f in d["items"] if f["status"] in ("open", "in_progress")), None)
        if op:
            r = requests.post(f"{API}/web/follow-ups/{op['id']}/reschedule", headers=U["sneha"]["h"], json={"date": "2020-01-01"})
            assert r.status_code == 400 and r.json()["detail"] == "Follow-up date must be in the future"
        assert requests.post(f"{API}/web/follow-ups/000000000000000000000000/reschedule", headers=U["sneha"]["h"], json={"date": FAR}).status_code == 404

    def test_attendance_every_day_every_employee(self):
        d = requests.get(f"{API}/web/attendance?range=week", headers=U["sneha"]["h"]).json()
        days = {r["date"] for r in d["rows"]}
        emps = {r["employee_id"] for r in d["rows"]}
        assert len(d["rows"]) == len(days) * len(emps)
        assert U["sid"]["id"] in emps and U["arjun"]["id"] not in emps
        labels = {r["status_label"] for r in d["rows"]}
        assert labels <= {"Checked in", "Checked out", "Not checked in", "Day off"}
        assert "Not checked in" in labels or "Day off" in labels


# ---------- Reports ----------
class TestReports:
    def test_reports_json_and_exports(self):
        from openpyxl import load_workbook
        sa = U["sa"]["h"]
        for kind, extra in (("attendance", ""), ("visits", "&group_by=customer"), ("follow-ups", ""), ("travel", "")):
            j = requests.get(f"{API}/reports/{kind}?range=month{extra}", headers=sa).json()
            assert j["header"] and any("Acme" in x for x in j["header"])
            x = requests.get(f"{API}/reports/{kind}?range=month{extra}&format=xlsx", headers=sa)
            assert x.status_code == 200
            rows = list(load_workbook(io.BytesIO(x.content)).active.iter_rows(values_only=True))
            head = " ".join(str(r[0]) for r in rows[:4])
            assert "Range:" in head and "Generated" in head, head
            p = requests.get(f"{API}/reports/{kind}?range=month{extra}&format=pdf", headers=sa)
            assert p.content[:4] == b"%PDF"
        sj = requests.get(f"{API}/reports/visits?range=month", headers=U["sneha"]["h"]).json()
        aj = requests.get(f"{API}/reports/visits?range=month", headers=sa).json()
        assert sj["totals"]["total"] <= aj["totals"]["total"]
        assert requests.get(f"{API}/reports/visits?group_by=bogus", headers=sa).status_code == 400
        assert requests.get(f"{API}/reports/visits?format=csv", headers=sa).status_code == 400
        assert requests.get(f"{API}/reports/bogus", headers=sa).status_code == 404


# ---------- Excel import ----------
def xlsx(header, rows):
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.append(header)
    for r in rows:
        ws.append(r)
    b = io.BytesIO(); wb.save(b); return b.getvalue()


class TestImport:
    def test_templates_and_file_rules(self):
        h = U["admin"]["h"]
        for k in ("meetings", "customers", "people"):
            r = requests.get(f"{API}/imports/{k}/template", headers=h)
            assert r.status_code == 200 and r.content[:2] == b"PK"
        assert requests.get(f"{API}/imports/bogus/template", headers=h).status_code == 404
        r = requests.post(f"{API}/imports/customers/preview", headers=h, files={"file": ("a.csv", b"name,category\nx,y", "text/csv")})
        assert r.status_code == 400 and ".xlsx" in r.json()["detail"]
        r = requests.post(f"{API}/imports/customers/preview", headers=h, files={"file": ("a.xlsx", xlsx(["name"], [["x"]]), "application/octet-stream")})
        assert r.status_code == 400 and r.json()["detail"].startswith("Missing columns:")
        big = xlsx(["name", "category", "site_address", "assigned_employee_email"], [[f"TEST_{i}", "Retail", "a", "x@y.z"] for i in range(2001)])
        r = requests.post(f"{API}/imports/customers/preview", headers=h, files={"file": ("big.xlsx", big, "application/octet-stream")})
        assert r.status_code == 400 and "2000" in r.json()["detail"]
        assert requests.post(f"{API}/imports/people/preview", headers=U["sid"]["h"], files={"file": ("p.xlsx", big, "x")}).status_code == 403

    def test_customers_people_meetings_flow(self):
        import asyncio
        from motor.motor_asyncio import AsyncIOMotorClient
        h = U["sneha"]["h"]
        meta = requests.get(f"{API}/customers/meta", headers=h).json()
        cat = (meta.get("categories") or ["Retail"])[0]
        cat = cat["name"] if isinstance(cat, dict) else cat
        stamp = int(time.time())
        name = f"TEST_ Imp Cust {stamp}"
        hdr = ["name", "category", "status", "site_name", "site_address", "lat", "lng", "contact_name", "contact_phone", "assigned_employee_email"]
        rows = [[name, cat, "lead", "Main", "TEST_ Imp addr", 19.1, 72.9, "TEST_ C", "+91 98200 00000", "siddharth.joshi@acme-demo.in"],
                [name, cat, "lead", "Main", "TEST_ Imp addr", 19.1, 72.9, "", "", "siddharth.joshi@acme-demo.in"],   # in-file dup
                ["TEST_ bad", "NoSuchCat", "lead", "", "", "abc", "1", "", "", "nobody@x.com"]]
        data = xlsx(hdr, rows)
        r = requests.post(f"{API}/imports/customers/preview", headers=h, files={"file": ("c.xlsx", data, "x")})
        assert r.status_code == 200, r.text
        pv = r.json()
        print("PREVIEW errors", pv["errors"])
        assert pv["total_rows"] == 3 and pv["valid_rows"] == 1 and pv["error_rows"] == 2
        assert all(re.match(r"Row \d+: ", e) for e in pv["errors"]) and any(e.startswith("Row 3: duplicate") for e in pv["errors"])
        lst = requests.get(f"{API}/customers?q={name}", headers=h).json()
        assert not [c for c in lst.get("items", []) if c["name"] == name]  # nothing saved
        r = requests.post(f"{API}/imports/confirm/{pv['token']}", headers=h)
        assert r.status_code == 200 and r.json()["message"] == "1 imported, 2 skipped", r.text
        assert requests.post(f"{API}/imports/confirm/{pv['token']}", headers=h).status_code == 400
        assert requests.post(f"{API}/imports/confirm/{pv['token']}", headers=U["admin"]["h"]).status_code == 404
        lst = requests.get(f"{API}/customers?q={name}", headers=h).json().get("items", [])
        imp = [c for c in lst if c["name"] == name]
        assert len(imp) == 1
        C["customers"].append(imp[0]["id"])
        r = requests.post(f"{API}/imports/customers/preview", headers=h, files={"file": ("c.xlsx", data, "x")}).json()
        assert r["valid_rows"] == 0 and any("Row 2: duplicate" in e for e in r["errors"])
        # meetings import against the imported customer
        mh = ["customer", "site", "date", "start_time", "duration_min", "priority", "timing", "employee_email", "purpose"]
        r = requests.post(f"{API}/imports/meetings/preview", headers=h, files={"file": ("m.xlsx", xlsx(mh, [
            [name, "Main", FAR, "09:30", 30, "low", "flexible", "siddharth.joshi@acme-demo.in", "TEST_ imp"],
            [name, "Main", "10/03/2027", "9", 30, "x", "y", "siddharth.joshi@acme-demo.in", "TEST_ imp bad"]]), "x")}).json()
        assert r["valid_rows"] == 1 and r["error_rows"] == 1, r
        c = requests.post(f"{API}/imports/confirm/{r['token']}", headers=h).json()
        assert c["message"] == "1 imported, 1 skipped", c
        # people import
        email = f"test_imp_{stamp}@example.com"
        ph = ["name", "email", "role", "phone", "employee_code", "manager_email", "region", "branch", "department"]
        r = requests.post(f"{API}/imports/people/preview", headers=U["admin"]["h"], files={"file": ("p.xlsx", xlsx(ph, [
            ["TEST_ Imp Person", email, "Field Employee", "", "", "sneha.patil@acme-demo.in", "", "", ""],
            ["TEST_ Dup", "siddharth.joshi@acme-demo.in", "Field Employee", "", "", "", "", "", ""],
            ["TEST_ Bad", "notanemail", "Wizard", "", "", "", "Nowhere", "", ""]]), "x")}).json()
        assert r["valid_rows"] == 1 and any("Row 3: duplicate" in e for e in r["errors"]), r
        c = requests.post(f"{API}/imports/confirm/{r['token']}", headers=U["admin"]["h"]).json()
        assert c["message"] == "1 imported, 2 skipped", c

        async def ids():
            db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
            u = await db.users.find_one({"email": email})
            ms = await db.meetings.find({"customer_name": name}).to_list(10)
            return str(u["_id"]), [str(m["_id"]) for m in ms]
        uid, mids = asyncio.run(ids())
        C["users"].append(uid); C["meetings"] += mids
        assert len(mids) == 1


# ---------- Settings / AI toggles ----------
class TestSettingsAI:
    def test_defaults_applied_to_new_plans(self):
        sa = U["sa"]["h"]
        assert requests.put(f"{API}/tracking/settings", headers=sa, json={"default_plan_mode": "bogus"}).status_code == 400
        r = requests.put(f"{API}/tracking/settings", headers=U["admin"]["h"], json={"default_plan_mode": "shortest", "default_travel_mode": "two_wheeler"})
        assert r.status_code == 200, r.text
        p = requests.get(f"{API}/plans/{U['sid']['id']}/{FAR}", headers=U["sid"]["h"]).json()
        assert p["mode"] == "shortest" and p["travel_mode"] == "two_wheeler", {k: p.get(k) for k in ("mode", "travel_mode")}

    def test_ai_toggles(self):
        sa, sid = U["sa"]["h"], U["sid"]["h"]
        assert requests.put(f"{API}/tracking/settings", headers=U["admin"]["h"], json={"ai_features": {"fill_ai": False}}).status_code == 403
        assert requests.put(f"{API}/tracking/settings", headers=sa, json={"ai_features": {"bogus": False}}).status_code == 400
        off = {k: False for k in ("why_order", "plan_ai", "dispatch_reason", "fill_ai", "follow_up_suggestions")}
        assert requests.put(f"{API}/tracking/settings", headers=sa, json={"ai_features": off}).status_code == 200
        me = requests.get(f"{API}/auth/me", headers=sid).json()
        assert me["company"]["ai_features"] == off
        msg = "This AI feature is turned off by your admin"
        cust = mk_customer(name="TEST_ P6 AI", addr="TEST_ AI road")
        m = mk_meeting(cust, date=FAR, t="11:00")
        for path in (f"plans/{U['sid']['id']}/{FAR}/why", f"plans/{U['sid']['id']}/{FAR}/ai-draft", f"meetings/{m['id']}/ai-fill",
                     f"meetings/{m['id']}/ai-suggestions/x/add"):
            r = requests.post(f"{API}/{path}", headers=sid, json={"notes": "x"})
            assert r.status_code == 403 and r.json()["detail"] == msg, (path, r.status_code, r.text)
        um = mk_meeting(cust, date=FAR, t="13:00", priority="urgent")
        import fixture_staff
        sid_u = requests.get(f"{API}/users/{U['sid']['id']}", headers=sa).json()
        hours = {k: U["settings0"][k] for k in ("working_days", "start", "end")}
        requests.put(f"{API}/tracking/settings", headers=sa, json={"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"})
        try:
            fx = [fixture_staff.make_checked_in(sa, U["sneha"]["id"], sid_u.get("user", sid_u).get("region_ids") or [], "TEST_ P6 Dispatch", 19.1197, 72.8468)]
        finally:
            requests.put(f"{API}/tracking/settings", headers=sa, json=hours)
        try:
            r = requests.post(f"{API}/meetings/{um['id']}/dispatch/candidates", headers=U["sneha"]["h"], json={})
        finally:
            fixture_staff.remove(sa, fx)
        print("DISPATCH off", r.status_code, r.text[:400])
        assert r.status_code == 200
        d = r.json()
        assert d.get("candidates") is not None and "ai_note" in d


# ---------- Retention / consent / audit ----------
class TestRetentionAudit:
    def test_retention_validation_purge_audit(self):
        sa = U["sa"]["h"]
        cur = U["settings0"]["location_retention_days"]
        for bad_v in (29, 731):
            assert requests.put(f"{API}/tracking/settings", headers=sa, json={"location_retention_days": bad_v}).status_code == 400
        assert requests.put(f"{API}/tracking/settings", headers=U["admin"]["h"], json={"location_retention_days": 90}).status_code == 403
        assert requests.put(f"{API}/tracking/settings", headers=sa, json={"location_retention_days": 730}).status_code == 200
        dis = requests.get(f"{API}/consent/disclosure", headers=U["sid"]["h"]).json()
        assert dis["retention_days"] == 730 and "730 days" in dis["text"]
        assert requests.put(f"{API}/tracking/settings", headers=sa, json={"location_retention_days": cur}).status_code == 200
        # Purge itself is covered on a throwaway company in tests/test_fieldpilot_phase6.py (never purge the demo company here).
        assert requests.get(f"{API}/tracking/settings", headers=sa).json().get("location_retention_days", cur) == cur

    def test_audit_filters_export(self):
        sa = U["sa"]["h"]
        acts = requests.get(f"{API}/audit/actions", headers=sa)
        assert acts.status_code == 200
        r = requests.get(f"{API}/audit?actor_id={U['sneha']['id']}&limit=20", headers=sa).json()["items"]
        assert all((x.get("actor") or {}).get("id") == U["sneha"]["id"] for x in r)
        r = requests.get(f"{API}/audit?target_type=meeting&limit=20", headers=sa).json()["items"]
        assert all(x["target"]["type"] == "meeting" for x in r)
        if r:
            t = requests.get(f"{API}/audit?target_id={r[0]['target']['id']}", headers=sa).json()["items"]
            assert t and all(x["target"]["id"] == r[0]["target"]["id"] for x in t)
        r = requests.get(f"{API}/audit?from=2099-01-01&to=2099-01-02", headers=sa).json()["items"]
        assert r == []
        x = requests.get(f"{API}/audit/export?action=location.purged", headers=sa)
        assert x.status_code == 200 and x.content[:2] == b"PK"
        assert requests.get(f"{API}/audit", headers=U["sneha"]["h"]).status_code == 403


# ---------- Theme ----------
class TestTheme:
    def test_theme_roundtrip(self):
        h = U["sid"]["h"]
        assert requests.put(f"{API}/auth/me/preferences", headers=h, json={"theme": "neon"}).status_code == 400
        assert requests.put(f"{API}/auth/me/preferences", headers=h, json={"theme": "dark"}).json()["theme"] == "dark"
        assert requests.get(f"{API}/auth/me", headers=h).json()["user"]["theme"] == "dark"
        assert login("siddharth.joshi@acme-demo.in")["d"]["user"]["theme"] == "dark"


# ---------- A2 end-of-day scoped ----------
class TestEOD:
    def test_eod_employee_scoped_far_future(self):
        r = requests.post(f"{API}/admin/end-of-day", headers=U["admin"]["h"], json={"date": "2027-12-31", "employee_id": U["kavya"]["id"]})
        assert r.status_code == 200, r.text
        print("EOD", r.text[:300])


# ---------- A1 voice transcripts (run last; slow) ----------
class TestVoiceScript:
    @pytest.mark.parametrize("lang", ["en", "hi"])
    def test_transcript_script(self, lang):
        sa = U["sa"]["h"]
        requests.put(f"{API}/tracking/settings", headers=sa, json={"ai_features": {"fill_ai": True, "follow_up_suggestions": True}})
        cust = mk_customer(name=f"TEST_ P6 voice {lang}", addr=f"TEST_ voice road {lang}")
        m = mk_meeting(cust, date=FAR, t="17:00" if lang == "en" else "18:00")
        with open(f"/app/backend/e1_tests/fixtures/tscheck_voice_{lang}.mp3", "rb") as fh:
            r = requests.post(f"{API}/files", headers=U["sid"]["h"], files={"file": (f"TEST_{lang}.mp3", fh.read(), "audio/mpeg")},
                              data={"kind": "voice", "owner_type": "meeting", "owner_id": m["id"], "duration_s": "5"})
        assert r.status_code == 201, r.text
        r = requests.post(f"{API}/meetings/{m['id']}/ai-fill", headers=U["sid"]["h"], json={}, timeout=180)
        print("AIFILL", lang, r.status_code, r.text[:600])
        assert r.status_code == 200, r.text
        tx = r.json()["transcript"]
        assert tx and not ARABIC.search(tx), tx
        if lang == "en":
            assert re.search(r"[A-Za-z]{3,}", tx) and not re.search(r"[\u0900-\u097F]", tx)
