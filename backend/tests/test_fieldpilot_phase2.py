# FieldPilot AI Phase 2 - Attendance & Live GPS backend tests (consent, attendance, settings, points ingest,
# offline sync, live scope, route/distance/stops, sample data, geofences, exceptions, WebSocket, openapi)
import json
import math
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import dotenv_values
from pymongo import MongoClient
from websockets.sync.client import connect

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or dotenv_values("/app/mobile/.env")["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
WS_URL = BASE_URL.replace("https://", "wss://").replace("http://", "ws://") + "/api/ws"
PW = "Demo@1234"
BENV = dotenv_values("/app/backend/.env")
MDB = MongoClient(BENV["MONGO_URL"])[BENV["DB_NAME"]]
SESSION_START = datetime.now(timezone.utc) - timedelta(seconds=5)
TEST_USERS = ["kavya.deshmukh@acme-demo.in", "aditi.kulkarni@acme-demo.in", "siddharth.joshi@acme-demo.in",
              "vignesh.rao@acme-demo.in", "divya.menon@acme-demo.in", "farhan.shaikh@acme-demo.in",
              "pooja.verma@acme-demo.in", "nikhil.pawar@acme-demo.in"]
WIDE = {"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}
STATE: dict = {}
GEOFENCES: list = []


def H(t):
    return {"Authorization": f"Bearer {t}"}


def tok(email):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": PW}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def hav(a, b):
    R = 6371008.8
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))


def pt(lat, lng, at, acc=12, mock=False, cid=None):
    return {"client_point_id": cid or f"TEST_{uuid.uuid4().hex}", "lat": lat, "lng": lng, "accuracy": acc,
            "recorded_at": iso(at), "is_mock": mock, "speed": None, "battery": 0.8}


@pytest.fixture(scope="module")
def T():
    t = {e: tok(e) for e in TEST_USERS}
    for e in ["admin@acme-demo.in", "sneha.patil@acme-demo.in", "arjun.singh@acme-demo.in", "rm.north@acme-demo.in",
              "karthik.reddy@acme-demo.in", "meera.nair@acme-demo.in"]:
        t[e] = tok(e)
    return t


@pytest.fixture(scope="module")
def U(T):
    items = requests.get(f"{API}/users", headers=H(T["admin@acme-demo.in"])).json()["items"]
    return {u["email"]: u for u in items}


@pytest.fixture(scope="module")
def R(T):
    return {r["name"]: r for r in requests.get(f"{API}/regions", headers=H(T["admin@acme-demo.in"])).json()["items"]}


@pytest.fixture(scope="module", autouse=True)
def cleanup(T):
    yield
    a = H(T["admin@acme-demo.in"])
    defaults = requests.get(f"{API}/tracking/settings", headers=a).json()["defaults"]
    requests.put(f"{API}/tracking/settings", headers=a, json=defaults)
    for gid in GEOFENCES:
        requests.delete(f"{API}/geofences/{gid}", headers=a)
    uids = [str(u["_id"]) for u in MDB.users.find({"email": {"$in": TEST_USERS}})]
    MDB.location_points.delete_many({"user_id": {"$in": uids}, "is_sample": {"$ne": True}, "received_at": {"$gte": SESSION_START}})
    MDB.attendance.delete_many({"user_id": {"$in": uids}, "is_sample": {"$ne": True}, "created_at": {"$gte": SESSION_START}})
    MDB.consents.delete_many({"user_id": {"$in": uids}, "agreed_at": {"$gte": SESSION_START}})
    MDB.timeline_events.delete_many({"user_id": {"$in": uids}, "is_sample": {"$ne": True}, "at": {"$gte": SESSION_START - timedelta(minutes=3)}})
    MDB.exceptions.delete_many({"user_id": {"$in": uids}, "created_at": {"$gte": SESSION_START}})
    MDB.tracking_state.delete_many({"user_id": {"$in": uids}})


def checkin(T, email, lat, lng, acc=15):
    h = H(T[email])
    assert requests.post(f"{API}/consent", headers=h, json={}).status_code == 200
    r = requests.post(f"{API}/attendance/check-in", headers=h, json={"lat": lat, "lng": lng, "accuracy": acc, "is_mock": False})
    assert r.status_code == 200, r.text
    return r.json()


# ---- Settings defaults + outside hours (REQ-62/63, JRN-46) ----
class TestSettingsAndHours:
    def test_defaults_match_req63(self, T):
        d = requests.get(f"{API}/tracking/settings", headers=H(T["admin@acme-demo.in"])).json()
        df = d["defaults"]
        assert df["working_days"] == [0, 1, 2, 3, 4, 5] and df["start"] == "09:00" and df["end"] == "19:00"
        assert (df["interval_s"], df["min_distance_m"], df["geofence_radius_m"], df["inactivity_min"], df["low_accuracy_m"]) == (60, 25, 150, 30, 100)
        assert d["timezone"] == "Asia/Kolkata"
        STATE["orig_settings"] = {k: d[k] for k in df}

    def test_put_forbidden_for_non_admin(self, T):
        r = requests.put(f"{API}/tracking/settings", headers=H(T["sneha.patil@acme-demo.in"]), json={"interval_s": 30})
        assert r.status_code == 403

    def test_persist_interval_and_end(self, T):
        a = H(T["admin@acme-demo.in"])
        r = requests.put(f"{API}/tracking/settings", headers=a, json={"interval_s": 30, "end": "18:00"})
        assert r.status_code == 200, r.text
        g = requests.get(f"{API}/tracking/settings", headers=a).json()
        assert g["interval_s"] == 30 and g["end"] == "18:00"
        bad = requests.put(f"{API}/tracking/settings", headers=a, json={"start": "19:00", "end": "18:00"})
        assert bad.status_code == 400

    def test_outside_hours_rejects(self, T):
        a = H(T["admin@acme-demo.in"])
        assert requests.put(f"{API}/tracking/settings", headers=a, json={**WIDE, "interval_s": 60}).status_code == 200
        e = "aditi.kulkarni@acme-demo.in"
        d = checkin(T, e, 18.5204, 73.8567, acc=250)  # JRN-43 low accuracy
        STATE["aditi_checkin"] = d["attendance"]["check_in"]
        assert d["attendance"]["check_in"]["low_accuracy_label"] == "Low accuracy (±250 m)"
        now = datetime.now(timezone.utc)
        # narrow hours so now is outside
        ist = now + timedelta(hours=5, minutes=30)
        if ist.hour >= 2:
            narrow = {"start": "00:00", "end": f"{ist.hour - 1:02d}:00"}
        else:
            narrow = {"start": "22:00", "end": "23:00"}
        assert requests.put(f"{API}/tracking/settings", headers=a, json=narrow).status_code == 200
        r = requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": [pt(18.5205, 73.8568, now)]}).json()
        assert r["accepted"] == 0 and r["rejected"][0]["reason"] == "outside_working_hours", r
        me = requests.get(f"{API}/attendance/me", headers=H(T[e])).json()
        assert me["paused_message"] == "Tracking paused: outside working hours" and me["tracking_active"] is False
        # a new check-in outside hours is refused
        k = H(T["kavya.deshmukh@acme-demo.in"])
        requests.post(f"{API}/consent", headers=k, json={})
        ci = requests.post(f"{API}/attendance/check-in", headers=k, json={"lat": 19.1, "lng": 72.8, "accuracy": 10})
        assert ci.status_code == 400 and ci.json()["detail"] == "Tracking paused: outside working hours", ci.text
        requests.post(f"{API}/consent/withdraw", headers=k)
        assert requests.put(f"{API}/tracking/settings", headers=a, json=WIDE).status_code == 200


# ---- Consent (REQ-58/59/60, JRN-38..40) ----
class TestConsent:
    def test_checkin_requires_consent(self, T):
        h = H(T["kavya.deshmukh@acme-demo.in"])
        me = requests.get(f"{API}/attendance/me", headers=h).json()
        assert me["consent"] is None and me["message"] == "Location consent is needed to start your day"
        r = requests.post(f"{API}/attendance/check-in", headers=h, json={"lat": 19.1, "lng": 72.8, "accuracy": 10})
        assert r.status_code == 403 and r.json()["detail"] == "Location consent is needed to start your day"

    def test_consent_record_and_withdraw_audit(self, T):
        h = H(T["kavya.deshmukh@acme-demo.in"])
        c = requests.post(f"{API}/consent", headers=h, json={}).json()["consent"]
        assert c["version"] == "2026-09-v1" and c["agreed_at"] and c["status"] == "active"
        assert requests.get(f"{API}/consent/me", headers=h).json()["consent"]["version"] == "2026-09-v1"
        r = requests.post(f"{API}/attendance/check-in", headers=h, json={"lat": 19.1197, "lng": 72.8468, "accuracy": 15})
        assert r.status_code == 200 and r.json()["attendance"]["status"] == "checked_in"
        assert requests.post(f"{API}/consent/withdraw", headers=h).status_code == 200
        me = requests.get(f"{API}/attendance/me", headers=h).json()
        assert me["consent"] is None and me["tracking_active"] is False
        assert me["attendance"]["status"] == "checked_out"
        p = requests.post(f"{API}/tracking/points", headers=h, json={"points": [pt(19.12, 72.85, datetime.now(timezone.utc))]}).json()
        assert p["accepted"] == 0 and p["rejected"][0]["reason"] == "consent_required"
        au = requests.get(f"{API}/audit", headers=H(T["admin@acme-demo.in"]), params={"action": "consent.withdrawn"}).json()
        assert any("Kavya" in json.dumps(i) for i in au["items"]), au


# ---- Attendance (REQ-64..69, JRN-41..45) ----
class TestAttendance:
    def test_location_off(self, T):
        h = H(T["siddharth.joshi@acme-demo.in"])
        requests.post(f"{API}/consent", headers=h, json={})
        r = requests.post(f"{API}/attendance/check-in", headers=h, json={"accuracy": None})
        assert r.status_code == 400 and r.json()["detail"] == "Location is off. Turn it on to check in."
        assert requests.get(f"{API}/attendance/me", headers=h).json()["attendance"] is None

    def test_idempotent_second_checkin(self, T):
        h = H(T["aditi.kulkarni@acme-demo.in"])
        r = requests.post(f"{API}/attendance/check-in", headers=h, json={"lat": 18.6, "lng": 73.9, "accuracy": 10}).json()
        assert r["already_checked_in"] is True and r["attendance"]["check_in"]["at"] == STATE["aditi_checkin"]["at"]
        aid = str(MDB.users.find_one({"email": "aditi.kulkarni@acme-demo.in"})["_id"])
        assert MDB.attendance.count_documents({"user_id": aid, "is_sample": {"$ne": True}}) == 1

    def test_checkout_hours_and_supervisor_view(self, T):
        h = H(T["aditi.kulkarni@acme-demo.in"])
        r = requests.post(f"{API}/attendance/check-out", headers=h, json={"lat": 18.5204, "lng": 73.8567, "accuracy": 20}).json()
        assert r["attendance"]["status"] == "checked_out" and r["attendance"]["working_hours_label"].endswith("m")
        assert r["tracking_active"] is False
        t = requests.get(f"{API}/attendance/today", headers=H(T["sneha.patil@acme-demo.in"])).json()
        row = next(i for i in t["items"] if i["user"]["name"] == "Aditi Kulkarni")
        assert row["status_label"] == "Checked out" and row["attendance"]["check_in"]["time"] and row["attendance"]["check_out"]["time"]
        assert row["attendance"]["check_in"]["place"]

    def test_today_scope(self, T, U):
        names = {i["user"]["name"] for i in requests.get(f"{API}/attendance/today", headers=H(T["arjun.singh@acme-demo.in"])).json()["items"]}
        assert names and "Aditi Kulkarni" not in names and "Siddharth Joshi" not in names
        assert requests.get(f"{API}/attendance/today", headers=H(T["kavya.deshmukh@acme-demo.in"])).status_code == 403
        admin = requests.get(f"{API}/attendance/today", headers=H(T["admin@acme-demo.in"])).json()
        assert len(admin["items"]) == 12


# ---- Points, offline batch, live scope, WS (REQ-70..81, JRN-47..55) ----
class TestLive:
    def test_points_accept_duplicate_reject(self, T):
        e = "siddharth.joshi@acme-demo.in"
        d = checkin(T, e, 19.1197, 72.8468)
        assert d["attendance"]["check_in"]["time"]
        now = datetime.now(timezone.utc)
        p1 = pt(19.1215, 72.8468, now, cid="TEST_sid_1")
        r = requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": [p1, pt(19.12, 72.85, now + timedelta(minutes=10))]}).json()
        assert r["accepted"] == 1 and r["rejected"][0]["reason"] == "future_timestamp"
        r2 = requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": [p1]}).json()
        assert r2 == {"accepted": 0, "duplicates": 1, "rejected": []}
        nc = requests.post(f"{API}/tracking/points", headers=H(T["vignesh.rao@acme-demo.in"]), json={"points": [pt(12.9, 77.6, now)]}).json()
        assert nc["rejected"][0]["reason"] in ("consent_required", "not_checked_in")

    def test_offline_batch_20_no_dups(self, T, U):
        e = "siddharth.joshi@acme-demo.in"
        base = datetime.now(timezone.utc) - timedelta(seconds=40)
        pts = [pt(19.1215 + 0.0005 * i, 72.8468, base + timedelta(seconds=2 * i), cid=f"TEST_off_{uuid.uuid4().hex}") for i in range(20)]
        shuffled = pts[::-1]  # out-of-order send
        r = requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": shuffled}).json()
        assert r["accepted"] == 20, r
        r2 = requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": pts}).json()
        assert r2["accepted"] == 0 and r2["duplicates"] == 20
        uid = U[e]["id"]
        locs = requests.get(f"{API}/tracking/users/{uid}/locations", headers=H(T["sneha.patil@acme-demo.in"])).json()["items"]
        times = [p["recorded_at"] for p in locs]
        assert times == sorted(times)
        assert MDB.location_points.count_documents({"client_point_id": {"$in": [p["client_point_id"] for p in pts]}}) == 20

    def test_live_scope_and_marker(self, T, U):
        checkin(T, "pooja.verma@acme-demo.in", 28.6315, 77.2167)
        sneha = requests.get(f"{API}/tracking/live", headers=H(T["sneha.patil@acme-demo.in"])).json()["items"]
        m = next(i for i in sneha if i["user"]["name"] == "Siddharth Joshi")
        assert m["status"] == "moving" and m["status_label"] == "Moving"
        assert m["last_point"]["accuracy"] is not None and m["distance_km"] > 0 and m["last_point"]["battery"] == 0.8
        arjun = {i["user"]["name"] for i in requests.get(f"{API}/tracking/live", headers=H(T["arjun.singh@acme-demo.in"])).json()["items"]}
        assert "Pooja Verma" in arjun and "Siddharth Joshi" not in arjun
        admin = {i["user"]["name"] for i in requests.get(f"{API}/tracking/live", headers=H(T["admin@acme-demo.in"])).json()["items"]}
        assert {"Pooja Verma", "Siddharth Joshi"} <= admin
        q = requests.get(f"{API}/tracking/live", headers=H(T["admin@acme-demo.in"]), params={"q": "sidd"}).json()["items"]
        assert [i["user"]["name"] for i in q] == ["Siddharth Joshi"]

    def test_rest_403(self, T, U):
        sid = U["siddharth.joshi@acme-demo.in"]["id"]
        a = H(T["arjun.singh@acme-demo.in"])
        assert requests.get(f"{API}/tracking/users/{sid}/locations", headers=a).status_code == 403
        assert requests.get(f"{API}/tracking/users/{sid}/route", headers=a).status_code == 403
        fe = H(T["pooja.verma@acme-demo.in"])
        assert requests.get(f"{API}/tracking/live", headers=fe).status_code == 403
        assert requests.get(f"{API}/tracking/users/{sid}/route", headers=fe).status_code == 403
        own = requests.get(f"{API}/tracking/users/{U['pooja.verma@acme-demo.in']['id']}/route", headers=fe)
        assert own.status_code == 200

    def test_ws_refusals(self, T, U, R):
        sid = U["siddharth.joshi@acme-demo.in"]["id"]
        with connect(f"{WS_URL}?token={T['arjun.singh@acme-demo.in']}", open_timeout=15) as ws:
            assert json.loads(ws.recv(timeout=10))["type"] == "hello"
            for sub in ({"type": "subscribe", "user_id": sid}, {"type": "subscribe", "region_id": R["West"]["id"]}):
                ws.send(json.dumps(sub))
                assert json.loads(ws.recv(timeout=10))["type"] == "subscription_refused"
        with connect(f"{WS_URL}?token={T['rm.north@acme-demo.in']}", open_timeout=15) as ws:
            ws.recv(timeout=10)
            ws.send(json.dumps({"type": "subscribe", "region_id": R["West"]["id"]}))
            assert json.loads(ws.recv(timeout=10))["type"] == "subscription_refused"
            ws.send(json.dumps({"type": "subscribe", "region_id": R["North"]["id"]}))
            assert json.loads(ws.recv(timeout=10))["type"] == "subscribed"
        with connect(f"{WS_URL}?token={T['pooja.verma@acme-demo.in']}", open_timeout=15) as ws:
            ws.recv(timeout=10)
            ws.send(json.dumps({"type": "subscribe", "scope": "team"}))
            assert json.loads(ws.recv(timeout=10))["type"] == "subscription_refused"
        with connect(f"{WS_URL}?token=bogus", open_timeout=15) as ws:
            assert json.loads(ws.recv(timeout=10))["code"] == "unauthorized"

    def test_ws_position_latency_and_no_leak(self, T, U):
        sid = U["siddharth.joshi@acme-demo.in"]["id"]
        with connect(f"{WS_URL}?token={T['sneha.patil@acme-demo.in']}", open_timeout=15) as sn, \
                connect(f"{WS_URL}?token={T['arjun.singh@acme-demo.in']}", open_timeout=15) as ar:
            sn.recv(timeout=10); ar.recv(timeout=10)
            sn.send(json.dumps({"type": "subscribe", "scope": "team"})); ar.send(json.dumps({"type": "subscribe", "scope": "team"}))
            assert json.loads(sn.recv(timeout=10))["type"] == "subscribed"
            assert json.loads(ar.recv(timeout=10))["type"] == "subscribed"
            lat = []
            for i in range(3):
                t0 = time.time()
                requests.post(f"{API}/tracking/points", headers=H(T["siddharth.joshi@acme-demo.in"]),
                              json={"points": [pt(19.135 + 0.002 * i, 72.8468, datetime.now(timezone.utc))]})
                while True:
                    m = json.loads(sn.recv(timeout=5))
                    if m.get("type") == "position" and m["marker"]["user"]["id"] == sid:
                        lat.append(time.time() - t0)
                        break
            assert max(lat) < 5, lat
            STATE["ws_latency"] = lat
            leaked = []
            try:
                while True:
                    m = json.loads(ar.recv(timeout=2))
                    if m.get("type") == "position" and m["marker"]["user"]["id"] == sid:
                        leaked.append(m)
            except TimeoutError:
                pass
            assert not leaked


# ---- Route, distance, sample data (REQ-83..88, 101, JRN-56..60) ----
class TestRoute:
    def test_distance_known_set(self, T, U):
        e = "vignesh.rao@acme-demo.in"
        d = checkin(T, e, 12.9716, 77.5946)
        c = datetime.fromisoformat(d["attendance"]["check_in"]["at"])
        seq, good = [], [(12.9716, 77.5946)]
        t = c + timedelta(seconds=1)
        for i in range(1, 7):
            p = (12.9716 + 0.0018 * i, 77.5946)
            seq.append(pt(*p, t)); good.append(p); t += timedelta(seconds=3)
            seq.append(pt(p[0] + 0.00004, p[1] + 0.00004, t)); t += timedelta(seconds=3)  # ~6 m jitter
        seq.append(pt(12.99, 77.62, t, acc=300)); t += timedelta(seconds=3)  # low accuracy, excluded
        r = requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": seq}).json()
        assert r["accepted"] == len(seq), r
        expected = sum(hav(good[i], good[i + 1]) for i in range(len(good) - 1)) / 1000
        route = requests.get(f"{API}/tracking/users/{U[e]['id']}/route", headers=H(T["karthik.reddy@acme-demo.in"])).json()
        got = route["summary"]["distance_km"]
        assert abs(got - expected) / expected <= 0.02, (got, expected)
        assert route["summary"]["excluded_low_accuracy"] == 1
        assert any(p["accuracy"] == 300 and "low_accuracy" in p["risk"] for p in route["points"])
        assert route["is_sample"] is False

    def test_no_data_day(self, T, U):
        r = requests.get(f"{API}/tracking/users/{U['vignesh.rao@acme-demo.in']['id']}/route", headers=H(T["admin@acme-demo.in"]),
                         params={"date": "2026-01-05"}).json()
        assert r["message"] == "No location data for this day" and r["points"] == []
        assert requests.get(f"{API}/tracking/users/{U['vignesh.rao@acme-demo.in']['id']}/route", headers=H(T["admin@acme-demo.in"]),
                            params={"date": "bad"}).status_code == 400

    def test_sample_routes(self, T, U):
        sample_day = MDB.location_points.find_one({"is_sample": True})["date"]
        a = H(T["admin@acme-demo.in"])
        for e in ("siddharth.joshi@acme-demo.in", "lakshmi.s@acme-demo.in", "amit.kumar@acme-demo.in"):
            r = requests.get(f"{API}/tracking/users/{U[e]['id']}/route", headers=a, params={"date": sample_day}).json()
            assert r["is_sample"] is True and len(r["points"]) > 50, e
            s = r["summary"]
            assert s["distance_km"] > 1 and s["first_time"] and s["last_time"] and s["stops_count"] >= 1
            for st in r["stops"]:
                assert st["duration_min"] >= 5 and st["arrival"] and st["departure"]
        live = requests.get(f"{API}/tracking/live", headers=a).json()["items"]
        assert all(not (m["last_point"] or {}).get("recorded_at", "").startswith(sample_day) for m in live)
        assert "Lakshmi Subramanian" not in {m["user"]["name"] for m in live}


# ---- Geofences (REQ-89..92, JRN-61/62) ----
class TestGeofences:
    def test_create_and_radius_validation(self, T):
        a = H(T["admin@acme-demo.in"])
        for rad in (20, 60000):
            r = requests.post(f"{API}/geofences", headers=a, json={"name": "TEST_bad", "type": "site", "lat": 19.1, "lng": 72.8, "radius_m": rad})
            assert r.status_code == 400 and r.json()["detail"] == "Radius must be between 50 m and 50 km"
        r = requests.post(f"{API}/geofences", headers=a, json={"name": "TEST_Andheri Office", "type": "site", "lat": 19.1197, "lng": 72.8468, "radius_m": 200})
        assert r.status_code == 201, r.text
        g = r.json(); GEOFENCES.append(g["id"]); STATE["andheri"] = g
        assert g["type_label"] == "Site" and g["radius_m"] == 200
        assert any(x["id"] == g["id"] for x in requests.get(f"{API}/geofences", headers=a).json()["items"])
        assert requests.post(f"{API}/geofences", headers=H(T["sneha.patil@acme-demo.in"]),
                             json={"name": "TEST_x", "type": "site", "lat": 1, "lng": 1, "radius_m": 100}).status_code == 403
        p = requests.patch(f"{API}/geofences/{g['id']}", headers=a, json={"radius_m": 10})
        assert p.status_code == 400

    def test_enter_exit_timeline(self, T, U):
        e = "farhan.shaikh@acme-demo.in"
        d = checkin(T, e, 19.1400, 72.8468)  # ~2.3 km north: outside
        c = datetime.fromisoformat(d["attendance"]["check_in"]["at"])
        seq = [pt(19.1300, 72.8468, c + timedelta(seconds=5)), pt(19.1198, 72.8469, c + timedelta(seconds=10)),
               pt(19.1199, 72.8468, c + timedelta(seconds=15)), pt(19.1300, 72.8468, c + timedelta(seconds=20))]
        assert requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": seq}).json()["accepted"] == 4
        ev = requests.get(f"{API}/tracking/users/{U[e]['id']}/route", headers=H(T["meera.nair@acme-demo.in"])).json()["events"]
        labels = [x["label"] for x in ev]
        assert "Entered TEST_Andheri Office" in labels and "Left TEST_Andheri Office" in labels, labels
        assert labels.index("Entered TEST_Andheri Office") < labels.index("Left TEST_Andheri Office")


# ---- Exceptions (REQ-93..99, JRN-63..69) with shortened thresholds ----
class TestExceptions:
    def test_setup(self, T, U):
        a = H(T["admin@acme-demo.in"])
        r = requests.post(f"{API}/geofences", headers=a, json={"name": "TEST_Chennai Work Area", "type": "work_area", "lat": 13.0827,
                                                                "lng": 80.2707, "radius_m": 1000, "assigned_user_ids": [U["divya.menon@acme-demo.in"]["id"]]})
        assert r.status_code == 201
        GEOFENCES.append(r.json()["id"])
        assert requests.put(f"{API}/tracking/settings", headers=a, json={"interval_s": 5, "no_signal_extra_min": 0, "inactivity_min": 1,
                                                                          "outside_work_area_min": 1, "poor_accuracy_min": 1}).status_code == 200
        d = checkin(T, "divya.menon@acme-demo.in", 13.2000, 80.2707)
        STATE["divya_c"] = datetime.fromisoformat(d["attendance"]["check_in"]["at"])

    def test_raise_all(self, T, U):
        e, c = "divya.menon@acme-demo.in", STATE["divya_c"]
        wait = (c + timedelta(seconds=130) - datetime.now(timezone.utc)).total_seconds()
        if wait > 0:
            time.sleep(wait)
        b1 = [pt(13.2000, 80.2707, c + timedelta(seconds=60)), pt(13.2001, 80.2707, c + timedelta(seconds=62), acc=300),
              pt(13.2001, 80.2707, c + timedelta(seconds=125), acc=300), pt(13.2000, 80.2708, c + timedelta(seconds=126), mock=True)]
        assert requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": b1}).json()["accepted"] == 4
        b2 = [pt(13.65, 80.2707, c + timedelta(seconds=186))]  # ~50 km in 60 s
        assert requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": b2}).json()["accepted"] == 1
        ex = requests.get(f"{API}/exceptions", headers=H(T["karthik.reddy@acme-demo.in"])).json()["items"]
        mine = {x["type"]: x for x in ex if x["user"]["name"] == "Divya Menon"}
        assert {"inactive", "outside_work_area", "gps_accuracy", "gps_mock", "gps_jump"} <= set(mine), mine.keys()
        assert mine["inactive"]["label"].startswith("Inactive for ") and mine["inactive"]["label"].endswith(" min")
        assert mine["gps_mock"]["label"] == "GPS risk: High — mock location"
        assert mine["gps_jump"]["label"] == "GPS risk: Medium — impossible jump"
        assert mine["gps_accuracy"]["label"] == "GPS risk: Low — poor accuracy"
        assert mine["outside_work_area"]["label"] == "Outside work area"
        assert all(x["time"] and x["lat"] is not None for x in mine.values())
        live = requests.get(f"{API}/tracking/live", headers=H(T["karthik.reddy@acme-demo.in"])).json()["items"]
        m = next(i for i in live if i["user"]["name"] == "Divya Menon")
        assert m["risk"][0] == "GPS risk: High — mock location"
        route = requests.get(f"{API}/tracking/users/{U[e]['id']}/route", headers=H(T["karthik.reddy@acme-demo.in"])).json()
        assert "GPS risk: High — mock location" in route["risk"] and any("mock" in p["risk"] for p in route["points"])

    def test_no_signal(self, T):
        c = STATE["divya_c"]
        deadline = time.time() + 150
        found = None
        while time.time() < deadline and not found:
            if datetime.now(timezone.utc) > c + timedelta(seconds=205):
                ex = requests.get(f"{API}/exceptions", headers=H(T["karthik.reddy@acme-demo.in"]), params={"type": "no_signal"}).json()["items"]
                found = next((x for x in ex if x["user"]["name"] == "Divya Menon"), None)
            if not found:
                time.sleep(10)
        assert found and found["label"].startswith("No signal since "), found
        live = requests.get(f"{API}/tracking/live", headers=H(T["karthik.reddy@acme-demo.in"])).json()["items"]
        m = next(i for i in live if i["user"]["name"] == "Divya Menon")
        assert m["status"] == "no_signal" and m["status_label"].startswith("No signal since ")

    def test_scope_and_filter(self, T):
        ar = requests.get(f"{API}/exceptions", headers=H(T["arjun.singh@acme-demo.in"])).json()
        assert all(x["user"]["name"] in ("Amit Kumar", "Pooja Verma", "Rahul Yadav") for x in ar["items"])
        f = requests.get(f"{API}/exceptions", headers=H(T["admin@acme-demo.in"]), params={"type": "gps_mock"}).json()["items"]
        assert f and all(x["type"] == "gps_mock" for x in f)
        allx = requests.get(f"{API}/exceptions", headers=H(T["admin@acme-demo.in"])).json()["items"]
        assert [x["created_time"] for x in allx] == sorted([x["created_time"] for x in allx], reverse=True) or len(allx) < 2
        assert requests.get(f"{API}/exceptions", headers=H(T["pooja.verma@acme-demo.in"])).status_code == 403


# ---- Stops detection with real (non-sample) points (REQ-85, JRN-58) ----
class TestStops:
    def test_stop_detected(self, T, U):
        e = "nikhil.pawar@acme-demo.in"
        a = H(T["admin@acme-demo.in"])
        requests.put(f"{API}/tracking/settings", headers=a, json={"interval_s": 60, "no_signal_extra_min": 5})
        d = checkin(T, e, 18.5600, 73.9000)
        c = datetime.fromisoformat(d["attendance"]["check_in"]["at"])
        wait = (c + timedelta(seconds=200) - datetime.now(timezone.utc)).total_seconds()
        if wait > 0:
            time.sleep(wait)
        seq = [pt(18.5600 + (0.00003 if i % 2 else 0), 73.9000, c - timedelta(seconds=100) + timedelta(seconds=30 * i)) for i in range(11)]
        seq += [pt(18.5650 + 0.003 * i, 73.9000, c + timedelta(seconds=235 + 5 * i)) for i in range(3)]  # pass-through
        r = requests.post(f"{API}/tracking/points", headers=H(T[e]), json={"points": seq}).json()
        assert r["accepted"] == len(seq), r
        route = requests.get(f"{API}/tracking/users/{U[e]['id']}/route", headers=H(T["sneha.patil@acme-demo.in"])).json()
        assert route["summary"]["stops_count"] == 1, route["stops"]
        st = route["stops"][0]
        assert st["duration_min"] >= 5 and st["arrival"] and st["departure"]


def test_openapi_has_phase2():
    paths = requests.get(f"{API}/openapi.json").json()["paths"]
    for p in ["/api/consent", "/api/consent/withdraw", "/api/attendance/check-in", "/api/attendance/check-out", "/api/attendance/today",
              "/api/tracking/points", "/api/tracking/live", "/api/tracking/settings", "/api/geofences", "/api/exceptions",
              "/api/tracking/users/{user_id}/route"]:
        assert p in paths, p
