"""Phase 4 retest of iteration_6 fixes: start_time 400, Fixed remove block + restore, open-ended repeat,
update_note clearing, needs-rescheduling auto-hide + dismiss. Uses explicit dates to avoid midnight flips."""
import os
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient
from bson import ObjectId

B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = "Demo@1234"
CREATED = []
SERIES = []


def login(email):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": PW}, timeout=30)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    s.uid = r.json()["user"]["id"]
    return s


@pytest.fixture(scope="module")
def sid():
    return login("siddharth.joshi@acme-demo.in")


@pytest.fixture(scope="module")
def sneha():
    return login("sneha.patil@acme-demo.in")


@pytest.fixture(scope="module")
def kavya():
    k = login("kavya.deshmukh@acme-demo.in")
    yield k
    for mid in CREATED:
        k.post(f"{B}/meetings/{mid}/cancel", json={"reason": "TEST_ cleanup"})
    if SERIES:  # stop open-ended TEST_ series from extending (no API to end a series)
        env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
        mc = MongoClient(env["MONGO_URL"].strip('"'))[env["DB_NAME"].strip('"')]
        for s in SERIES:
            mc.meeting_series.update_one({"_id": ObjectId(s)}, {"$set": {"active": False}})


@pytest.fixture(scope="module")
def admin():
    return login("admin@acme-demo.in")


@pytest.fixture(scope="module")
def day(sid):
    return sid.get(f"{B}/plans/{sid.uid}/tomorrow").json()["date"]


def plan(s, uid, d):
    r = s.get(f"{B}/plans/{uid}/{d}", timeout=60)
    assert r.status_code == 200, r.text
    return r.json()


def _site(s):
    cs = s.get(f"{B}/customers").json()
    for c in cs.get("items", cs):
        full = s.get(f"{B}/customers/{c['id']}").json()
        full = full.get("customer", full)
        for site in full.get("sites", []):
            if site.get("lat") is not None:
                return c["id"], site["id"]
    pytest.skip("no site")


# 1. invalid start time
def test_invalid_start_time_400(sid, day):
    for bad in ("99:99", "abc", "25:00"):
        r = sid.patch(f"{B}/plans/{sid.uid}/{day}", json={"start_time": bad})
        assert r.status_code == 400, (bad, r.status_code, r.text)
        assert r.json()["detail"] == "Enter the start time as HH:MM"


# 2. fixed remove blocked, flexible remove + restore
def test_remove_fixed_blocked(sneha, sid, day):
    p = plan(sid, sid.uid, day)
    fixed = next(s["meeting"]["id"] for s in p["stops"] if s["meeting"]["timing"] == "fixed")
    for who in (sneha, sid):
        r = who.post(f"{B}/plans/{sid.uid}/{day}/stops/{fixed}/remove")
        assert r.status_code == 400, r.text
        assert r.json()["detail"].startswith("Fixed meetings stay in the plan")
    assert fixed in [s["meeting"]["id"] for s in plan(sid, sid.uid, day)["stops"]]


def test_remove_flexible_and_restore(sid, day):
    p = plan(sid, sid.uid, day)
    n = len(p["stops"])
    flex = next(s["meeting"] for s in p["stops"] if s["meeting"]["timing"] == "flexible")
    r = sid.post(f"{B}/plans/{sid.uid}/{day}/stops/{flex['id']}/remove")
    assert r.status_code == 200, r.text
    j = r.json()
    assert flex["id"] not in [s["meeting"]["id"] for s in j["stops"]]
    rem = [x for x in j["removed"] if x["meeting_id"] == flex["id"]]
    assert rem and rem[0]["customer_name"] == flex["customer"]["name"] and rem[0]["start_time"] == flex["start_time"]
    r = sid.post(f"{B}/plans/{sid.uid}/{day}/stops/{flex['id']}/restore")
    assert r.status_code == 200, r.text
    j = r.json()
    assert flex["id"] in [s["meeting"]["id"] for s in j["stops"]] and len(j["stops"]) == n
    assert all(x["meeting_id"] != flex["id"] for x in j["removed"])
    again = sid.post(f"{B}/plans/{sid.uid}/{day}/stops/{flex['id']}/restore")
    assert again.status_code == 400
    assert sid.post(f"{B}/plans/{sid.uid}/{day}/stops/{ObjectId()}/remove").status_code == 404


# 3. repeat without until/count
def test_repeat_open_ended(kavya):
    cid, site = _site(kavya)
    today = date.fromisoformat(plan(kavya, kavya.uid, "today")["date"])
    d0 = today + timedelta(days=(1 - today.weekday()) % 7 or 7)  # next Tuesday
    r = kavya.post(f"{B}/meetings", json={"customer_id": cid, "site_id": site, "date": d0.isoformat(), "start_time": "16:30",
                                           "duration_min": 30, "purpose": "TEST_ open_repeat", "confirm_overlap": True,
                                           "repeat": {"freq": "weekly", "weekdays": [1]}})
    assert r.status_code == 201, r.text
    j = r.json()
    j = j.get("meeting", j)
    to = (today + timedelta(days=70)).isoformat()
    items = kavya.get(f"{B}/meetings", params={"employee": kavya.uid, "from": d0.isoformat(), "to": to}).json()["items"]
    occ = sorted([m for m in items if m.get("purpose") == "TEST_ open_repeat"], key=lambda m: m["date"])
    CREATED.extend(m["id"] for m in occ)
    env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
    mc = MongoClient(env["MONGO_URL"].strip('"'))[env["DB_NAME"].strip('"')]
    doc = mc.meetings.find_one({"_id": ObjectId(j["id"])})
    SERIES.append(doc["recurrence_id"])
    print("occurrences:", len(occ), occ[0]["date"], occ[-1]["date"], occ[0].get("repeat_label"))
    assert 7 <= len(occ) <= 10
    assert date.fromisoformat(occ[-1]["date"]) <= today + timedelta(days=60)
    assert all(date.fromisoformat(m["date"]).weekday() == 1 for m in occ)


# 4. update_note cleared
def test_update_note_cleared(sid, sneha, day):
    u = sid.uid
    assert sid.post(f"{B}/plans/{u}/{day}/submit").status_code == 200
    j = sneha.patch(f"{B}/plans/{u}/{day}", json={"mode": "balanced"}).json()
    assert j["status_label"] == "Approved with changes" and j["update_note"] == "Plan updated by Sneha Patil"
    j = sid.post(f"{B}/plans/{u}/{day}/submit").json()
    assert j["status_label"] == "Submitted" and j["update_note"] is None, j["update_note"]
    j = sneha.patch(f"{B}/plans/{u}/{day}", json={"mode": "balanced"}).json()
    assert j["update_note"]
    # employee edits an 'Approved with changes' plan -> back to Submitted; note should not be stale
    j = sid.patch(f"{B}/plans/{u}/{day}", json={"start_time": "09:30"}).json()
    print("after employee edit:", j["status_label"], j["update_note"])
    emp_edit_note = j["update_note"]
    j = sneha.post(f"{B}/plans/{u}/{day}/request-changes", json={"comment": "TEST_ note check"}).json()
    assert j["status_label"] == "Changes requested" and j["update_note"] is None
    sid.post(f"{B}/plans/{u}/{day}/submit")
    sneha.patch(f"{B}/plans/{u}/{day}", json={"mode": "balanced"})
    j = sneha.post(f"{B}/plans/{u}/{day}/approve").json()
    assert j["status_label"] == "Approved" and j["update_note"] is None
    assert plan(sid, u, day)["update_note"] is None
    assert emp_edit_note is None, f"stale note after employee edit: {emp_edit_note}"


# 5. needs rescheduling hides on cancel; dismiss
def test_needs_rescheduling_cancel_and_dismiss(kavya, admin):
    cid, site = _site(kavya)
    d = "2026-12-10"
    other = [m for m in admin.get(f"{B}/meetings", params={"from": d, "to": d}).json().get("items", [])
             if m["status"] in ("planned", "missed")]
    if other:
        pytest.skip(f"other meetings exist on {d}; not running company-wide end-of-day")
    ids = []
    for t in ("10:00", "11:00"):
        r = kavya.post(f"{B}/meetings", json={"customer_id": cid, "site_id": site, "date": d, "start_time": t, "duration_min": 30,
                                               "timing": "fixed", "purpose": "TEST_ nr", "confirm_overlap": True})
        assert r.status_code == 201, r.text
        ids.append((r.json().get("meeting") or r.json())["id"])
    CREATED.extend(ids)
    res = admin.post(f"{B}/admin/end-of-day", json={"date": d, "employee_id": kavya.uid}).json()
    assert res["needs_rescheduling"] == 2, res
    nxt = res["next_working_day"]
    nr = [x["meeting_id"] for x in plan(kavya, kavya.uid, nxt)["needs_rescheduling"]]
    assert set(ids) <= set(nr)
    assert kavya.post(f"{B}/meetings/{ids[0]}/cancel", json={"reason": "TEST_ cancel"}).status_code == 200
    nr = [x["meeting_id"] for x in plan(kavya, kavya.uid, nxt)["needs_rescheduling"]]
    assert ids[0] not in nr and ids[1] in nr
    r = kavya.post(f"{B}/plans/{kavya.uid}/{nxt}/needs-rescheduling/{ids[1]}/dismiss")
    assert r.status_code == 200, r.text
    assert ids[1] not in [x["meeting_id"] for x in r.json()["needs_rescheduling"]]
    assert ids[1] not in [x["meeting_id"] for x in plan(kavya, kavya.uid, nxt)["needs_rescheduling"]]


# 7. awaiting list reflects approval
def test_awaiting_list_after_approve(sid, sneha, day):
    sid.post(f"{B}/plans/{sid.uid}/{day}/submit")
    assert any(i["employee"]["id"] == sid.uid for i in sneha.get(f"{B}/plans/awaiting-approval").json()["items"])
    sneha.post(f"{B}/plans/{sid.uid}/{day}/approve")
    assert not any(i["employee"]["id"] == sid.uid and i["date"] == day for i in sneha.get(f"{B}/plans/awaiting-approval").json()["items"])


def test_route_fallback_still(sid, day):
    p = plan(sid, sid.uid, day)
    assert p["route_error"] == "Route data unavailable: Google Maps key not configured" and p["totals"] is None
    assert all(s["eta"] is None and s["travel_km"] is None and s["travel_min"] is None for s in p["stops"])
