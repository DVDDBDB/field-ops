# FieldPilot Phase 2 retest: settings end<start validation, consent withdraw -> re-consent resumes same record, offline batch idempotency
import os
from datetime import datetime, timedelta, timezone

import pytest
import requests

API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = "Demo@1234"
EMP = "rahul.yadav@acme-demo.in"
WIDE = {"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}


def login(email):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def admin():
    h = login("admin@acme-demo.in")
    assert requests.put(f"{API}/tracking/settings", headers=h, json=WIDE).status_code == 200
    start = datetime.now(timezone.utc) - timedelta(seconds=5)
    yield h
    # teardown: restore defaults + remove this module's attendance/points/consents for EMP
    defaults = requests.get(f"{API}/tracking/settings", headers=h).json()["defaults"]
    requests.put(f"{API}/tracking/settings", headers=h, json=defaults)
    from dotenv import dotenv_values
    from pymongo import MongoClient
    env = dotenv_values("/app/backend/.env")
    db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
    uid = str(db.users.find_one({"email": EMP})["_id"])
    db.location_points.delete_many({"user_id": uid, "is_sample": {"$ne": True}, "received_at": {"$gte": start}})
    db.attendance.delete_many({"user_id": uid, "is_sample": {"$ne": True}, "created_at": {"$gte": start}})
    db.consents.delete_many({"user_id": uid, "agreed_at": {"$gte": start}})
    db.timeline_events.delete_many({"user_id": uid, "is_sample": {"$ne": True}, "at": {"$gte": start}})
    db.tracking_state.delete_many({"user_id": uid})


@pytest.fixture(scope="module")
def emp():
    return login(EMP)


# FIX 3: end before start rejected, nothing saved
def test_settings_end_before_start(admin):
    before = requests.get(f"{API}/tracking/settings", headers=admin).json()
    r = requests.put(f"{API}/tracking/settings", headers=admin, json={"start": "09:00", "end": "08:00"})
    assert r.status_code == 400
    assert "Working hours must end after they start" in r.text
    after = requests.get(f"{API}/tracking/settings", headers=admin).json()
    assert (after["start"], after["end"]) == (before["start"], before["end"])


# FIX 4: withdraw -> re-consent -> check-in resumes same record
def test_withdraw_reconsent_resume(admin, emp):
    assert requests.post(f"{API}/consent", headers=emp, json={}).status_code == 200
    fix = {"lat": 28.6315, "lng": 77.2167, "accuracy": 15, "is_mock": False}
    r1 = requests.post(f"{API}/attendance/check-in", headers=emp, json=fix)
    assert r1.status_code == 200, r1.text
    att_id = r1.json()["attendance"]["id"]
    w = requests.post(f"{API}/consent/withdraw", headers=emp)
    assert w.status_code == 200 and w.json()["consent"] is None
    me = requests.get(f"{API}/attendance/me", headers=emp).json()
    assert me["attendance"]["status"] == "checked_out"
    assert me["attendance"]["check_out"]["reason"] == "consent_withdrawn"
    # check-in without consent -> 403
    assert requests.post(f"{API}/attendance/check-in", headers=emp, json=fix).status_code == 403
    assert requests.post(f"{API}/consent", headers=emp, json={}).status_code == 200
    r2 = requests.post(f"{API}/attendance/check-in", headers=emp, json=fix)
    assert r2.status_code == 200
    d = r2.json()
    assert d["already_checked_in"] is True
    assert d["attendance"]["status"] == "checked_in"
    assert d["attendance"]["id"] == att_id
    assert d["tracking_active"] is True


# FIX 2 (server side): 20 queued points upload once; resend = all duplicates
def test_offline_batch_idempotent(emp):
    now = datetime.now(timezone.utc)
    pts = [{"client_point_id": f"TEST_retest-{now.timestamp()}-{i}", "lat": 28.6315 + i * 0.0005, "lng": 77.2167,
            "accuracy": 12, "recorded_at": (now - timedelta(seconds=60 - i * 3)).isoformat().replace("+00:00", "Z"),
            "is_mock": False, "speed": None, "battery": 0.8} for i in range(20)]
    r = requests.post(f"{API}/tracking/points", headers=emp, json={"points": pts})
    assert r.status_code == 200, r.text
    first = r.json()
    r2 = requests.post(f"{API}/tracking/points", headers=emp, json={"points": pts})
    second = r2.json()
    print("first", first, "second", second)
    assert first["accepted"] + len(first["rejected"]) == 20
    assert second["accepted"] == 0 and second["duplicates"] == first["accepted"]
