"""Throwaway, checked-in field employees for dispatcher tests (keeps demo people untouched)."""
import os
import uuid
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
NEW_PW = "Fixture@1234"


def make_checked_in(admin_h: dict, manager_id: str, region_ids: list, name: str, lat: float, lng: float) -> dict:
    email = f"test_fx_{uuid.uuid4().hex[:8]}@example.com"
    r = requests.post(f"{API}/users", headers=admin_h, json={"name": name, "email": email, "role": "field_employee",
                                                               "manager_id": manager_id, "region_ids": region_ids})
    assert r.status_code == 201, r.text
    uid, temp = r.json()["user"]["id"], r.json()["temporary_password"]
    tok = requests.post(f"{API}/auth/login", json={"email": email, "password": temp}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert requests.post(f"{API}/auth/change-password", headers=h, json={"new_password": NEW_PW}).status_code == 200
    tok = requests.post(f"{API}/auth/login", json={"email": email, "password": NEW_PW}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    requests.post(f"{API}/consent", headers=h, json={})
    r = requests.post(f"{API}/attendance/check-in", headers=h, json={"lat": lat, "lng": lng, "accuracy": 12, "is_mock": False})
    assert r.status_code in (200, 201), r.text
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    requests.post(f"{API}/tracking/points", headers=h, json={"points": [{"client_point_id": f"TEST_fx_{uuid.uuid4().hex}", "lat": lat, "lng": lng,
                                                                        "accuracy": 12, "recorded_at": now, "is_mock": False}]})
    return {"id": uid, "h": h, "name": name, "email": email}


def remove(admin_h: dict, staff: list[dict]) -> None:
    """Check out, deactivate and purge everything the fixture employees produced."""
    from pymongo import MongoClient
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    for s in staff:
        requests.post(f"{API}/attendance/check-out", headers=s["h"], json={"lat": 19.06, "lng": 72.87, "accuracy": 15, "is_mock": False})
        requests.post(f"{API}/users/{s['id']}/deactivate", headers=admin_h)
    ids = [s["id"] for s in staff]
    for coll in ("attendance", "location_points", "tracking_state", "timeline_events", "consents", "exceptions", "notifications", "sessions"):
        db[coll].delete_many({"user_id": {"$in": ids}})
    db.plans.delete_many({"employee_id": {"$in": ids}})
    from bson import ObjectId
    db.users.delete_many({"_id": {"$in": [ObjectId(i) for i in ids]}})  # fixture people never linger in the demo team
