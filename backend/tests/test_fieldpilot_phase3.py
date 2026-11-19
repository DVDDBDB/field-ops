# FieldPilot AI Phase 3 - Customers & Site Visits backend tests (customers CRUD/scoping, sites/contacts, categories,
# meetings scheduling/overlap, arrival/departure, reports, files (object storage + signed links), follow-ups,
# visit history, missed visits -> exceptions). Cleans up everything it creates and restores tracking settings.
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from bson import ObjectId
from dotenv import dotenv_values
from pymongo import MongoClient

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or dotenv_values("/app/mobile/.env")["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
PW = "Demo@1234"
BENV = dotenv_values("/app/backend/.env")
MDB = MongoClient(BENV["MONGO_URL"])[BENV["DB_NAME"]]
START = datetime.now(timezone.utc) - timedelta(seconds=5)
IST = timezone(timedelta(hours=5, minutes=30))
SITE = (19.1197, 72.8468)
FAR = (19.1300, 72.8468)  # ~1.1 km north
S: dict = {"customers": [], "meetings": [], "files": [], "followups": [], "companies": []}
TOK: dict = {}


def H(t):
    return {"Authorization": f"Bearer {t}"}


def tok(email):
    if email not in TOK:
        r = requests.post(f"{API}/auth/login", json={"email": email, "password": PW}, timeout=30)
        assert r.status_code == 200, r.text
        TOK[email] = r.json()["token"]
    return TOK[email]


SID, SNEHA, ADMIN, AMIT, ARJUN, RMWS = ("siddharth.joshi@acme-demo.in", "sneha.patil@acme-demo.in", "admin@acme-demo.in",
                                        "amit.kumar@acme-demo.in", "arjun.singh@acme-demo.in", "rm.westsouth@acme-demo.in")


def get(email, path, **kw):
    return requests.get(f"{API}{path}", headers=H(tok(email)), timeout=60, **kw)


def post(email, path, body=None, **kw):
    return requests.post(f"{API}{path}", headers=H(tok(email)), json=body, timeout=120, **kw)


def patch(email, path, body):
    return requests.patch(f"{API}{path}", headers=H(tok(email)), json=body, timeout=60)


def today():
    return datetime.now(IST).strftime("%Y-%m-%d")


def hhmm(delta_min):
    return (datetime.now(IST) + timedelta(minutes=delta_min)).strftime("%H:%M")


@pytest.fixture(scope="module", autouse=True)
def setup_teardown():
    r = get(ADMIN, "/tracking/settings")
    assert r.status_code == 200
    orig = r.json()
    S["orig_settings"] = {k: orig[k] for k in ("working_days", "start", "end", "missed_visit_grace_min")}
    sid_uid = str(MDB.users.find_one({"email": SID})["_id"])
    S["sid_uid"] = sid_uid
    S["sid_had_consent"] = MDB.consents.count_documents({"user_id": sid_uid}) > 0
    yield
    requests.put(f"{API}/tracking/settings", headers=H(tok(ADMIN)), json=S["orig_settings"], timeout=30)
    mids = S["meetings"]
    MDB.meetings.delete_many({"_id": {"$in": [ObjectId(m) for m in mids]}})
    MDB.follow_ups.delete_many({"$or": [{"meeting_id": {"$in": mids}}, {"_id": {"$in": [ObjectId(f) for f in S["followups"]]}},
                                        {"customer_id": {"$in": S["customers"]}}]})
    MDB.files.delete_many({"_id": {"$in": [ObjectId(f) for f in S["files"]]}})
    MDB.exceptions.delete_many({"meeting_id": {"$in": mids}})
    MDB.customers.delete_many({"_id": {"$in": [ObjectId(c) for c in S["customers"]]}})
    MDB.audit_logs.delete_many({"target.id": {"$in": S["customers"] + mids}, "at": {"$gte": START}}) if "audit_logs" in MDB.list_collection_names() else None
    MDB.attendance.delete_many({"user_id": sid_uid, "is_sample": {"$ne": True}, "created_at": {"$gte": START}})
    if not S["sid_had_consent"]:
        MDB.consents.delete_many({"user_id": sid_uid, "agreed_at": {"$gte": START}})
    MDB.timeline_events.delete_many({"user_id": sid_uid, "is_sample": {"$ne": True}, "at": {"$gte": START - timedelta(minutes=3)}})
    MDB.tracking_state.delete_many({"user_id": sid_uid})
    for cid in S["companies"]:
        for coll in ("users", "sessions", "audit_logs", "regions", "teams"):
            MDB[coll].delete_many({"company_id": cid})
        MDB.companies.delete_one({"_id": ObjectId(cid)})


# ---------- Customers ----------
class TestCustomers:
    def test_meta_and_categories(self):
        r = get(SID, "/customers/meta")
        assert r.status_code == 200
        d = r.json()
        assert "Retail" in d["categories"] and d["default_radius_m"] == 150 and d["can_manage_categories"] is False
        assert get(SNEHA, "/customers/meta").json()["employees"], "Supervisor meta should list team employees"

    def test_category_admin_only(self):
        assert post(SID, "/customer-categories", {"name": "TEST_Cat"}).status_code == 403
        r = post(ADMIN, "/customer-categories", {"name": "TEST_Cat"})
        assert r.status_code == 201 and "TEST_Cat" in r.json()["items"]
        assert post(ADMIN, "/customer-categories", {"name": "test_cat"}).status_code == 409
        r = requests.delete(f"{API}/customer-categories/TEST_Cat", headers=H(tok(ADMIN)), timeout=30)
        assert r.status_code == 200 and "TEST_Cat" not in r.json()["items"]

    def test_site_without_location_400(self):
        r = post(SID, "/customers", {"name": "TEST_NoLoc", "category": "Retail", "sites": [{"name": "X", "address": "Y"}]})
        assert r.status_code == 400 and r.json()["detail"] == "Add a map location for this site"

    def test_fe_create_forced_lead_self(self):
        r = post(SID, "/customers", {"name": "TEST_FE Customer", "category": "Retail", "status": "active", "tags": ["TEST"],
                                     "assigned_employee_id": str(MDB.users.find_one({"email": AMIT})["_id"]),
                                     "sites": [{"name": "Andheri", "address": "TEST Andheri", "lat": SITE[0], "lng": SITE[1]}],
                                     "contacts": [{"name": "TEST Contact", "phone": "9876543210"}]})
        assert r.status_code == 201, r.text
        d = r.json()
        S["customers"].append(d["id"]); S["cid"] = d["id"]; S["site_id"] = d["sites"][0]["id"]
        S["contact_id"] = d["contacts"][0]["id"]
        assert d["status"] == "lead"
        assert d["assigned_employee"]["name"] == "Siddharth Joshi"
        assert d["assigned_supervisor"]["name"] == "Sneha Patil"
        assert d["sites"][0]["radius_m"] == 150 and d["contacts"][0]["phone"] == "+919876543210"
        g = get(SID, f"/customers/{d['id']}")
        assert g.status_code == 200 and g.json()["name"] == "TEST_FE Customer"

    def test_scoping(self):
        cid = S["cid"]
        assert get(SNEHA, f"/customers/{cid}").status_code == 200
        assert get(ADMIN, f"/customers/{cid}").status_code == 200
        assert get(RMWS, f"/customers/{cid}").status_code == 200
        for who in (AMIT, ARJUN):
            r = get(who, f"/customers/{cid}")
            assert r.status_code == 403 and r.json()["detail"] == "This customer is outside your scope", (who, r.text)
        ids = {c["id"] for c in get(AMIT, "/customers").json()["items"]}
        assert cid not in ids

    def test_cross_company_404(self):
        email = f"test_{uuid.uuid4().hex[:8]}@example.com"
        r = requests.post(f"{API}/auth/register-company", json={"company_name": "TEST_Co", "name": "TEST Owner",
                                                                  "email": email, "password": "TestPass@123"}, timeout=30)
        assert r.status_code in (200, 201), r.text
        S["companies"].append(r.json()["company"]["id"])
        r2 = requests.get(f"{API}/customers/{S['cid']}", headers=H(r.json()["token"]), timeout=30)
        assert r2.status_code == 404

    def test_list_search_filters(self):
        r = get(SNEHA, "/customers", params={"q": "TEST_FE"})
        assert r.status_code == 200 and r.json()["count"] >= 1
        assert any(c["id"] == S["cid"] for c in r.json()["items"])
        r = get(SNEHA, "/customers", params={"status": "lead", "category": "Retail", "employee": S["sid_uid"], "tag": "test"})
        assert any(c["id"] == S["cid"] for c in r.json()["items"])
        r = get(SNEHA, "/customers", params={"status": "active", "q": "TEST_FE"})
        assert r.json()["count"] == 0
        all_sid = get(SID, "/customers").json()
        assert all_sid["count"] >= 4 and all(c["assigned_employee"]["id"] == S["sid_uid"] for c in all_sid["items"])

    def test_sites_contacts_subresources(self):
        cid = S["cid"]
        r = post(SID, f"/customers/{cid}/sites", {"name": "NoLoc"})
        assert r.status_code == 400 and r.json()["detail"] == "Add a map location for this site"
        r = post(SID, f"/customers/{cid}/sites", {"name": "TEST Site2", "lat": 19.06, "lng": 72.86, "radius_m": 300})
        assert r.status_code == 201 and len(r.json()["sites"]) == 2
        sid2 = r.json()["sites"][1]["id"]
        r = patch(SID, f"/customers/{cid}/sites/{sid2}", {"name": "TEST Site2b", "lat": 19.06, "lng": 72.86})
        assert r.status_code == 200 and r.json()["sites"][1]["name"] == "TEST Site2b"
        r = requests.delete(f"{API}/customers/{cid}/sites/{sid2}", headers=H(tok(SID)), timeout=30)
        assert r.status_code == 200 and len(r.json()["sites"]) == 1
        r = post(SID, f"/customers/{cid}/contacts", {"name": "TEST C2", "phone": "12345"})
        assert r.status_code == 400
        r = post(SID, f"/customers/{cid}/contacts", {"name": "TEST C2", "phone": "+919812345678", "email": "c2@example.com"})
        assert r.status_code == 201 and len(r.json()["contacts"]) == 2
        c2 = r.json()["contacts"][1]["id"]
        r = requests.delete(f"{API}/customers/{cid}/contacts/{c2}", headers=H(tok(SID)), timeout=30)
        assert len(r.json()["contacts"]) == 1

    def test_patch_customer_fe_cannot_reassign(self):
        r = patch(SID, f"/customers/{S['cid']}", {"assigned_employee_id": str(MDB.users.find_one({"email": AMIT})["_id"])})
        assert r.status_code == 403
        r = patch(SNEHA, f"/customers/{S['cid']}", {"status": "active", "notes": "TEST notes"})
        assert r.status_code == 200 and r.json()["status"] == "active"


# ---------- Meetings ----------
class TestMeetings:
    def test_fe_cannot_schedule_for_other(self):
        amit = str(MDB.users.find_one({"email": AMIT})["_id"])
        r = post(SID, "/meetings", {"customer_id": S["cid"], "site_id": S["site_id"], "date": today(),
                                    "start_time": hhmm(60), "employee_id": amit})
        assert r.status_code == 403

    def test_fixed_and_overlap(self):
        S["t1"] = hhmm(40)
        r = post(SNEHA, "/meetings", {"customer_id": S["cid"], "site_id": S["site_id"], "contact_id": S["contact_id"],
                                      "date": today(), "start_time": S["t1"], "duration_min": 30, "timing": "fixed",
                                      "priority": "high", "purpose": "TEST visit", "employee_id": S["sid_uid"]})
        assert r.status_code == 201, r.text
        m = r.json(); S["meetings"].append(m["id"]); S["m1"] = m["id"]
        assert m["status"] == "planned" and m["priority"] == "high" and m["timing"] == "fixed"
        body = {"customer_id": S["cid"], "site_id": S["site_id"], "date": today(), "start_time": hhmm(50),
                "duration_min": 30, "timing": "flexible"}
        r = post(SID, "/meetings", body)
        assert r.status_code == 409 and r.json()["detail"] == f"Overlaps with TEST_FE Customer at {S['t1']}", r.text
        r = post(SID, "/meetings", {**body, "confirm_overlap": True})
        assert r.status_code == 201
        S["meetings"].append(r.json()["id"]); S["m2"] = r.json()["id"]

    def test_site_delete_blocked_by_upcoming(self):
        # iteration 4 retest: site delete is blocked while planned meetings exist (company+customer scoped)
        r = requests.delete(f"{API}/customers/{S['cid']}/sites/{S['site_id']}", headers=H(tok(SID)), timeout=30)
        assert r.status_code == 400 and r.json()["detail"] == "This site has upcoming meetings", r.text

    def test_list_and_scope(self):
        r = get(SID, "/meetings", params={"from": today(), "to": today()})
        ids = [m["id"] for m in r.json()["items"]]
        assert S["m1"] in ids and S["m2"] in ids
        r = get(SNEHA, "/meetings", params={"employee": S["sid_uid"]})
        assert S["m1"] in [m["id"] for m in r.json()["items"]]
        assert get(AMIT, f"/meetings/{S['m1']}").status_code == 403
        assert get(ARJUN, "/meetings", params={"employee": S["sid_uid"]}).status_code in (403, 404)

    def test_report_before_arrival(self):
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "x", "outcome": "interested"})
        assert r.status_code == 400 and r.json()["detail"] == "Mark arrival before submitting a report"

    def test_arrival_requires_checkin(self):
        att = get(SID, "/attendance/me").json()
        if MDB.attendance.count_documents({"user_id": S["sid_uid"], "date": today(), "is_sample": {"$ne": True}}):
            pytest.skip(f"Siddharth already checked in today: {att}")
        r = post(SID, f"/meetings/{S['m1']}/arrive", {"lat": SITE[0], "lng": SITE[1], "accuracy": 10})
        assert r.status_code == 400 and r.json()["detail"] == "Check in for the day first"

    def test_checkin_for_day(self):
        r = requests.put(f"{API}/tracking/settings", headers=H(tok(ADMIN)),
                         json={"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}, timeout=30)
        assert r.status_code == 200, r.text
        assert post(SID, "/consent", {}).status_code in (200, 201)
        r = post(SID, "/attendance/check-in", {"lat": SITE[0], "lng": SITE[1], "accuracy": 15, "is_mock": False})
        assert r.status_code in (200, 201), r.text

    def test_arrive_far_and_with_reason(self):
        r = post(SID, f"/meetings/{S['m1']}/arrive", {"lat": FAR[0], "lng": FAR[1], "accuracy": 10})
        assert r.status_code == 400, r.text
        det = r.json()["detail"]
        assert det.startswith("You are ") and det.endswith(" m from the site. Move closer to check in."), det
        r = post(SID, f"/meetings/{S['m1']}/arrive", {"lat": FAR[0], "lng": FAR[1], "accuracy": 10, "reason": "TEST gate closed"})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_progress"
        r = get(SNEHA, f"/meetings/{S['m1']}")
        a = r.json()["arrival"]
        assert a["flag"].startswith("Outside site radius (") and a["within_radius"] is False and a["reason"] == "TEST gate closed"
        assert post(SID, f"/meetings/{S['m1']}/arrive", {"lat": SITE[0], "lng": SITE[1]}).status_code == 400

    def test_report_validation(self):
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "  ", "outcome": None})
        assert r.status_code == 400 and r.json()["detail"] == "Add notes and an outcome to complete this visit"
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "TEST n", "outcome": "follow_up_needed",
                                                      "follow_up": {"date": "2020-01-01", "time": "10:00"}})
        assert r.status_code == 400 and r.json()["detail"] == "Follow-up date must be in the future"
        # iteration 5 retest: invalid outcome -> 422 with allowed list; missing outcome / empty notes -> 400
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "TEST n", "outcome": "positive"})
        assert r.status_code == 422 and r.json()["detail"] == ("Unknown outcome 'positive'. Use one of: interested, order_placed, "
                                                               "follow_up_needed, issue_resolved, not_interested, other"), r.text
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "TEST n"})
        assert r.status_code == 400 and r.json()["detail"] == "Add notes and an outcome to complete this visit"
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "", "outcome": "interested"})
        assert r.status_code == 400 and r.json()["detail"] == "Add notes and an outcome to complete this visit"
        assert MDB.meetings.find_one({"_id": ObjectId(S["m1"])}).get("report") in (None, {})

    def test_photo_upload_and_limits(self):
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 500
        files = {"file": ("test_photo.png", png, "image/png")}
        r = requests.post(f"{API}/files", headers=H(tok(SID)), files=files,
                          data={"kind": "photo", "owner_type": "meeting", "owner_id": S["m1"], "client_id": f"TEST-{uuid.uuid4()}"}, timeout=120)
        assert r.status_code == 201, r.text
        f = r.json(); S["files"].append(f["id"]); S["file"] = f
        assert f["url"].startswith(f"/api/files/{f['id']}/content?exp=")
        big = b"0" * (10 * 1024 * 1024 + 10)
        r = requests.post(f"{API}/files", headers=H(tok(SID)), files={"file": ("big.jpg", big, "image/jpeg")},
                          data={"kind": "photo", "owner_type": "meeting", "owner_id": S["m1"]}, timeout=180)
        assert r.status_code == 413 and r.json()["detail"] == "File too large", r.text[:200]
        r = requests.post(f"{API}/files", headers=H(tok(SID)), files={"file": ("v.m4a", b"abc", "audio/mp4")},
                          data={"kind": "voice", "owner_type": "meeting", "owner_id": S["m1"], "duration_s": "601"}, timeout=60)
        assert r.status_code == 400 and r.json()["detail"] == "Recording limit is 10 minutes"
        # iteration 4 retest: voice without duration_s must be rejected
        r = requests.post(f"{API}/files", headers=H(tok(SID)), files={"file": ("v.m4a", b"abc", "audio/mp4")},
                          data={"kind": "voice", "owner_type": "meeting", "owner_id": S["m1"]}, timeout=60)
        assert r.status_code == 400 and r.json()["detail"] == "Add the recording length", r.text
        r = requests.post(f"{API}/files", headers=H(tok(SID)), files={"file": ("v.m4a", b"abcd" * 100, "audio/mp4")},
                          data={"kind": "voice", "owner_type": "meeting", "owner_id": S["m1"], "duration_s": "12"}, timeout=60)
        assert r.status_code == 201; S["files"].append(r.json()["id"])

    def test_file_content_access(self):
        f = S["file"]
        base = f"{API}/files/{f['id']}/content"
        r = requests.get(base, headers=H(tok(SID)), timeout=60)
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
        assert requests.get(base, headers=H(tok(SNEHA)), timeout=60).status_code == 200
        assert requests.get(f"{BASE_URL}{f['url']}", timeout=60).status_code == 200
        assert requests.get(base, timeout=30).status_code == 401
        assert requests.get(base, params={"exp": int(time.time()) + 600, "sig": "deadbeef"}, timeout=30).status_code == 403
        assert requests.get(base, params={"exp": int(time.time()) - 10, "sig": "x" * 32}, timeout=30).status_code == 403
        assert requests.get(base, headers=H(tok(AMIT)), timeout=30).status_code == 403
        assert MDB.files.find_one({"_id": ObjectId(f["id"])}).get("storage_path") and "data" not in MDB.files.find_one({"_id": ObjectId(f["id"])})

    def test_report_submit_autodepart_followup(self):
        due = (datetime.now(IST) + timedelta(days=2)).strftime("%Y-%m-%d")
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "TEST notes", "outcome": "follow_up_needed",
                                                      "work_completed": "demo", "requirements": "none",
                                                      "follow_up": {"date": due, "time": "11:00", "remarks": "TEST call back"}})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "completed" and d["departure"]["auto"] is True and d["report"]["outcome_label"] == "Follow-up needed"
        assert len(d["follow_ups"]) == 1 and d["follow_ups"][0]["status"] == "open"
        S["fu"] = d["follow_ups"][0]["id"]; S["followups"].append(S["fu"])
        r = post(SID, f"/meetings/{S['m1']}/report", {"notes": "again", "outcome": "interested"})
        assert r.status_code == 409 and r.json()["detail"] == "This report has been submitted and is read-only"
        png = {"file": ("late.png", b"\x89PNG" + b"1" * 50, "image/png")}
        r = requests.post(f"{API}/files", headers=H(tok(SID)), files=png,
                          data={"kind": "photo", "owner_type": "meeting", "owner_id": S["m1"]}, timeout=60)
        assert r.status_code == 409

    def test_manager_edit_report_audit(self):
        assert patch(SID, f"/meetings/{S['m1']}/report", {"notes": "hack"}).status_code == 403
        r = patch(SNEHA, f"/meetings/{S['m1']}/report", {"notes": "TEST edited by supervisor"})
        assert r.status_code == 200 and r.json()["report"]["notes"] == "TEST edited by supervisor"
        assert any(h["type"] == "report_edited" for h in r.json()["history"])
        # iteration 5 retest: PATCH with bad outcome -> 422, report unchanged
        r = patch(SNEHA, f"/meetings/{S['m1']}/report", {"outcome": "positive"})
        assert r.status_code == 422 and r.json()["detail"].startswith("Unknown outcome 'positive'. Use one of:"), r.text
        assert get(SNEHA, f"/meetings/{S['m1']}").json()["report"]["outcome"] == "follow_up_needed"
        r = get(ADMIN, "/audit", params={"action": "report.edited"})
        assert r.status_code == 200, r.text
        assert S["m1"] in str(r.json()), "Report edited audit entry not found"

    def test_arrive_near_depart_report(self):
        m2 = S["m2"]
        r = post(SID, f"/meetings/{m2}/arrive", {"lat": SITE[0] + 0.0003, "lng": SITE[1], "accuracy": 8})
        assert r.status_code == 200 and r.json()["arrival"]["within_radius"] is True and r.json()["arrival"]["flag"] is None
        r = post(SID, f"/meetings/{m2}/depart", {"lat": SITE[0], "lng": SITE[1]})
        assert r.status_code == 200 and r.json()["status"] == "report_pending"
        assert r.json()["departure"]["time_on_site_min"] >= 0 and r.json()["time_on_site_label"]
        r = post(SID, f"/meetings/{m2}/report", {"notes": "TEST ok", "outcome": "order_placed", "client_id": "TEST-rep-1", "queued": True})
        assert r.status_code == 200 and r.json()["status"] == "completed" and r.json()["report"]["synced_later"] is True
        r = post(SID, f"/meetings/{m2}/report", {"notes": "TEST ok", "outcome": "order_placed", "client_id": "TEST-rep-1", "queued": True})
        assert r.status_code == 200, "idempotent replay of queued report should succeed"

    def test_customer_document_and_detail(self):
        r = requests.post(f"{API}/files", headers=H(tok(SID)), files={"file": ("TEST_doc.pdf", b"%PDF-1.4 test", "application/pdf")},
                          data={"kind": "document", "owner_type": "customer", "owner_id": S["cid"]}, timeout=60)
        assert r.status_code == 201, r.text
        S["files"].append(r.json()["id"])
        d = get(SNEHA, f"/customers/{S['cid']}").json()
        doc = d["documents"][0]
        assert doc["name"] == "TEST_doc.pdf" and doc["size_label"] and doc["uploader"]["name"] == "Siddharth Joshi" and doc["date"]
        assert len(d["visits"]) >= 2 and d["visits"][0]["start_at"] >= d["visits"][-1]["start_at"]
        assert any(f["id"] == S["fu"] for f in d["follow_ups"])


# ---------- Follow-ups, history, missed ----------
class TestFollowUpsHistoryMissed:
    def test_my_followups_overdue(self):
        r = get(SID, "/follow-ups", params={"scope": "my"})
        d = r.json()
        assert r.status_code == 200 and d["overdue_count"] >= 1, "Demo overdue follow-up missing"
        assert any(i["id"] == S["fu"] for i in d["items"])
        assert get(SID, "/follow-ups", params={"scope": "team"}).status_code == 403

    def test_team_followups_and_done(self):
        d = get(SNEHA, "/follow-ups", params={"scope": "team"}).json()
        assert any(i["id"] == S["fu"] for i in d["items"])
        assert patch(AMIT, f"/follow-ups/{S['fu']}", {"status": "done"}).status_code == 403
        r = patch(SID, f"/follow-ups/{S['fu']}", {"status": "done"})
        assert r.status_code == 200 and r.json()["status"] == "done"
        r = post(SID, "/follow-ups", {"customer_id": S["cid"], "date": "2020-01-01", "time": "09:00"})
        assert r.status_code == 400 and r.json()["detail"] == "Follow-up date must be in the future"

    def test_visit_history(self):
        r = get(SNEHA, "/visits/history", params={"employee": S["sid_uid"], "from": today(), "to": today()})
        assert r.status_code == 200
        items = r.json()["items"]
        ids = [i["id"] for i in items]
        assert S["m1"] in ids and S["m2"] in ids
        assert all(items[i]["start_at"] >= items[i + 1]["start_at"] for i in range(len(items) - 1))
        assert get(AMIT, "/visits/history", params={"employee": S["sid_uid"]}).status_code in (403, 404)

    def test_missed_visit_to_exceptions(self):
        past = (datetime.now(IST) - timedelta(minutes=45)).strftime("%H:%M")
        if past > datetime.now(IST).strftime("%H:%M"):
            pytest.skip("near midnight")
        r = post(SID, "/meetings", {"customer_id": S["cid"], "site_id": S["site_id"], "date": today(), "start_time": past,
                                    "duration_min": 15, "confirm_overlap": True})
        assert r.status_code == 201, r.text
        mid = r.json()["id"]; S["meetings"].append(mid)
        assert get(SID, f"/meetings/{mid}").json()["status"] == "planned", "Grace 60 should keep it planned"
        r = requests.put(f"{API}/tracking/settings", headers=H(tok(ADMIN)), json={"missed_visit_grace_min": 0}, timeout=30)
        assert r.status_code == 200, r.text
        try:
            d = get(SID, f"/meetings/{mid}").json()
            assert d["status"] == "missed" and d["can"]["arrive"] is False
            ex = get(SNEHA, "/exceptions", params={"type": "missed_visit"}).json()["items"]
            assert any(e["label"] == f"Missed visit: TEST_FE Customer at {past}" for e in ex), ex[:3]
        finally:
            requests.put(f"{API}/tracking/settings", headers=H(tok(ADMIN)),
                         json={"missed_visit_grace_min": S["orig_settings"]["missed_visit_grace_min"]}, timeout=30)

    def test_places_suggest_503(self):
        r = get(SID, "/places/suggest", params={"q": "Andheri"})
        assert r.status_code == 503 and r.json()["detail"] == "Address suggestions unavailable: Google Maps key not configured"
