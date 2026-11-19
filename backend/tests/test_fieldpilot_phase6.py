"""Phase 6 backend tests: web endpoints, report exports match JSON (Q-45), retention purge (shortened), AI toggles, web guard."""
import asyncio
import datetime as dt
import io
import os

import requests
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv("/app/mobile/.env")
B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = os.environ.get("DEMO_PASSWORD", "Demo@1234")


def H(email, web=False):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": PW}, headers={"X-Client": "web"} if web else {})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_web_guard_for_field_employee():
    r = requests.post(f"{B}/auth/login", json={"email": "siddharth.joshi@acme-demo.in", "password": PW}, headers={"X-Client": "web"})
    assert r.status_code == 403 and "web dashboard is for managers" in r.json()["detail"]
    sid = H("siddharth.joshi@acme-demo.in")
    assert requests.get(f"{B}/web/access", headers=sid).json()["allowed"] is False
    assert requests.get(f"{B}/web/overview", headers=sid).status_code == 403
    assert requests.get(f"{B}/web/access", headers=H("sneha.patil@acme-demo.in", web=True)).json()["allowed"] is True


def test_overview_scope_and_ranges():
    sa, sneha = H("superadmin@acme-demo.in"), H("sneha.patil@acme-demo.in")
    for rng in ("today", "week", "month"):
        a = requests.get(f"{B}/web/overview?range={rng}", headers=sa)
        assert a.status_code == 200, a.text
    s = requests.get(f"{B}/web/overview?range=month", headers=sneha).json()["kpis"]
    a = requests.get(f"{B}/web/overview?range=month", headers=sa).json()["kpis"]
    assert s["employees"] <= a["employees"] and s["planned"] <= a["planned"]
    assert requests.get(f"{B}/web/overview?range=custom&from=2026-01-10&to=2026-01-01", headers=sa).status_code == 400


def test_q45_exports_match_json():
    from openpyxl import load_workbook
    sa = H("superadmin@acme-demo.in")
    for kind, extra in (("attendance", ""), ("visits", "&group_by=employee"), ("visits", "&group_by=supervisor"), ("follow-ups", ""), ("travel", "")):
        j = requests.get(f"{B}/reports/{kind}?range=week{extra}", headers=sa).json()
        x = requests.get(f"{B}/reports/{kind}?range=week{extra}&format=xlsx", headers=sa)
        p = requests.get(f"{B}/reports/{kind}?range=week{extra}&format=pdf", headers=sa)
        assert x.status_code == 200 and p.status_code == 200 and p.content[:4] == b"%PDF"
        ws = load_workbook(io.BytesIO(x.content)).active
        rows = list(ws.iter_rows(values_only=True))
        assert rows[0][0].startswith("Acme") and "Range:" in rows[1][0]
        data = rows[5:5 + len(j["rows"])]
        assert len(data) == len(j["rows"])
        totals_line = [r for r in rows if r and r[0] == "Totals"][0]
        for k, v in j["totals"].items():
            if k.startswith("working"):  # still ticking for people checked in right now
                continue
            assert f"{k.replace('_', ' ')}: {v}" in totals_line
        demo_rows = sum(1 for r in j["rows"] if r.get("demo"))
        assert sum(1 for r in data if r[-1] == "Demo") == demo_rows


def test_visit_board_move_requires_confirm_fixed_and_bulk_message():
    sneha = H("sneha.patil@acme-demo.in")
    board = requests.get(f"{B}/web/visits?tab=planned&range=month", headers=sneha).json()
    assert set(board["counts"]) >= {"planned", "completed", "missed", "urgent"}
    fixed = next((m for m in board["items"] if m["timing"] == "fixed"), None)
    if fixed:
        r = requests.post(f"{B}/web/visits/{fixed['id']}/move", headers=sneha, json={"start_time": "18:55"})
        assert r.status_code == 409
    r = requests.post(f"{B}/web/visits/bulk-assign", headers=sneha, json={"meeting_ids": ["000000000000000000000000"], "employee_id": board["items"][0]["employee"]["id"] if board["items"] else "x"})
    assert r.status_code in (200, 403, 404)
    if r.status_code == 200:
        assert r.json()["message"].endswith("1 skipped")


def test_follow_up_reschedule_past_rule():
    sneha = H("sneha.patil@acme-demo.in")
    items = requests.get(f"{B}/web/follow-ups?range=month", headers=sneha).json()["items"]
    open_ = next((f for f in items if f["status"] in ("open", "in_progress")), None)
    assert open_
    r = requests.post(f"{B}/web/follow-ups/{open_['id']}/reschedule", headers=sneha, json={"date": "2020-01-01"})
    assert r.status_code == 400 and r.json()["detail"] == "Follow-up date must be in the future"


def test_ai_toggle_rejects_and_hides():
    sa, sid = H("superadmin@acme-demo.in"), H("siddharth.joshi@acme-demo.in")
    assert requests.put(f"{B}/tracking/settings", headers=H("admin@acme-demo.in"), json={"ai_features": {"why_order": False}}).status_code == 403
    try:
        assert requests.put(f"{B}/tracking/settings", headers=sa, json={"ai_features": {"why_order": False, "plan_ai": False}}).status_code == 200
        assert requests.get(f"{B}/auth/me", headers=sid).json()["company"]["ai_features"]["why_order"] is False
        uid = requests.get(f"{B}/auth/me", headers=sid).json()["user"]["id"]
        r = requests.post(f"{B}/plans/{uid}/tomorrow/ai-draft", headers=sid, json={})
        assert r.status_code == 403 and r.json()["detail"] == "This AI feature is turned off by your admin"
        assert requests.get(f"{B}/plans/{uid}/tomorrow", headers=sid).status_code == 200  # engine keeps working
    finally:
        requests.put(f"{B}/tracking/settings", headers=sa, json={"ai_features": {"why_order": True, "plan_ai": True}})


def test_retention_validation_and_disclosure():
    sa = H("superadmin@acme-demo.in")
    cur = requests.get(f"{B}/tracking/settings", headers=sa).json()["location_retention_days"]
    try:
        assert requests.put(f"{B}/tracking/settings", headers=sa, json={"location_retention_days": 29}).status_code == 400
        assert requests.put(f"{B}/tracking/settings", headers=sa, json={"location_retention_days": 731}).status_code == 400
        assert requests.put(f"{B}/tracking/settings", headers=sa, json={"location_retention_days": 45}).status_code == 200
        assert "kept for 45 days" in requests.get(f"{B}/consent/disclosure", headers=sa).json()["text"]
    finally:
        requests.put(f"{B}/tracking/settings", headers=sa, json={"location_retention_days": cur})


def test_retention_purge_on_throwaway_company():
    """Purge runs against a TEST company only, so demo GPS history is never touched."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from core.models import Company
    from services import retention

    async def run():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        retention.db = db  # bind the service to this event loop's client
        retention.audit.db = db
        now = dt.datetime.now(dt.timezone.utc)
        res = await db.companies.insert_one({"name": "TEST_ retention co", "slug": f"test-retention-{now.timestamp()}", "timezone": "Asia/Kolkata",
                                             "currency": "INR", "country": "IN", "is_demo": False, "status": "active",
                                             "tracking_settings": {"location_retention_days": 30}, "created_at": now, "updated_at": now})
        cid = str(res.inserted_id)
        try:
            await db.location_points.insert_many([
                {"company_id": cid, "user_id": "TEST_u", "client_point_id": "TEST_a", "date": "x", "recorded_at": now - dt.timedelta(days=31), "lat": 1, "lng": 1},
                {"company_id": cid, "user_id": "TEST_u", "client_point_id": "TEST_b", "date": "y", "recorded_at": now - dt.timedelta(days=5), "lat": 1, "lng": 1}])
            company = Company.from_mongo(await db.companies.find_one({"_id": res.inserted_id}))
            out = await retention.purge_company(company)
            assert out["retention_days"] == 30 and out["deleted_points"] == 1
            assert await db.location_points.count_documents({"company_id": cid}) == 1
            assert await db.audit_logs.count_documents({"company_id": cid, "action": "location.purged"}) == 1
        finally:
            await db.location_points.delete_many({"company_id": cid})
            await db.audit_logs.delete_many({"company_id": cid})
            await db.companies.delete_one({"_id": res.inserted_id})

    asyncio.run(run())


def _mongo():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def test_import_confirm_counts_preview_error_rows():
    """BUG-P6-1: 8 valid + 2 invalid → '8 imported, 2 skipped' with reasons."""
    sup, emp = H("sneha.patil@acme-demo.in"), H("siddharth.joshi@acme-demo.in")
    eid = requests.get(f"{B}/auth/me", headers=emp).json()["user"]["id"]
    db = _mongo()
    comp = str(db.companies.find_one({"is_demo": True})["_id"])
    c = requests.post(f"{B}/customers", headers=sup, json={"name": "tscheck Import Cust", "category": "Retail", "status": "active",
                      "assigned_employee_id": eid, "sites": [{"name": "Main", "address": "Kurla West, Mumbai", "lat": 19.07, "lng": 72.88}],
                      "contacts": [{"name": "TEST c", "phone": "+919800000001"}]})
    assert c.status_code == 201
    try:
        f = open(os.path.join(os.path.dirname(__file__), "..", "e1_tests", "fixtures", "p6_meetings_import.xlsx"), "rb").read()
        pv = requests.post(f"{B}/imports/meetings/preview", headers=sup, files={"file": ("p6.xlsx", f)}).json()
        assert (pv["valid_rows"], pv["error_rows"]) == (8, 2)
        cf = requests.post(f"{B}/imports/confirm/{pv['token']}", headers=sup).json()
        assert cf["message"] == "8 imported, 2 skipped" and cf["skipped_count"] == 2
        assert all(s.startswith("Row ") for s in cf["skipped"])
    finally:
        db.meetings.delete_many({"company_id": comp, "purpose": {"$regex": "tscheck"}})
        db.customers.delete_many({"company_id": comp, "name": "tscheck Import Cust"})


def test_plan_review_notifies_employee():
    """BUG-P6-2: approve / approve-with-changes / request-changes notify the employee (fixture dates only)."""
    sup, emp = H("sneha.patil@acme-demo.in"), H("siddharth.joshi@acme-demo.in")
    eid = requests.get(f"{B}/auth/me", headers=emp).json()["user"]["id"]
    db = _mongo()
    dates = ["2031-02-03", "2031-02-04"]
    try:
        requests.post(f"{B}/plans/{eid}/{dates[0]}/submit", headers=emp)
        assert requests.post(f"{B}/plans/{eid}/{dates[0]}/approve", headers=sup).status_code == 200
        assert requests.post(f"{B}/plans/{eid}/{dates[0]}/request-changes", headers=sup, json={"comment": "Swap stops"}).status_code == 200
        requests.post(f"{B}/plans/{eid}/{dates[1]}/submit", headers=emp)
        assert requests.patch(f"{B}/plans/{eid}/{dates[1]}", headers=sup, json={"start_time": "09:30"}).json()["status"] == "approved_with_changes"
        titles = [n["title"] for n in db.notifications.find({"user_id": eid, "link.date": {"$in": dates}})]
        assert "Plan approved by Sneha Patil" in titles
        assert "Changes requested by Sneha Patil: Swap stops" in titles
        assert "Plan updated by Sneha Patil" in titles
    finally:
        db.plans.delete_many({"employee_id": eid, "date": {"$in": dates}})
        db.notifications.delete_many({"user_id": eid, "link.date": {"$in": dates}})
