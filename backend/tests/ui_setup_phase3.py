# Helper for Phase 3 UI testing: setup/teardown actions via API (usage: python ui_setup_phase3.py <action> [args])
import json
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import dotenv_values

API = dotenv_values("/app/mobile/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
IST = timezone(timedelta(hours=5, minutes=30))


def tok(email):
    return requests.post(f"{API}/auth/login", json={"email": email, "password": "Demo@1234"}, timeout=30).json()["token"]


def H(email):
    return {"Authorization": f"Bearer {tok(email)}"}


act = sys.argv[1]
if act == "fixed":  # cid, offset_min
    cid, off = sys.argv[2], int(sys.argv[3])
    c = requests.get(f"{API}/customers/{cid}", headers=H("siddharth.joshi@acme-demo.in")).json()
    t = (datetime.now(IST) + timedelta(minutes=off)).strftime("%H:%M")
    r = requests.post(f"{API}/meetings", headers=H("siddharth.joshi@acme-demo.in"), json={
        "customer_id": cid, "site_id": c["sites"][0]["id"], "date": datetime.now(IST).strftime("%Y-%m-%d"),
        "start_time": t, "duration_min": 30, "timing": "fixed", "purpose": "TEST fixed", "confirm_overlap": True})
    print(r.status_code, r.json().get("id"), t)
elif act == "wide":
    print(requests.put(f"{API}/tracking/settings", headers=H("admin@acme-demo.in"),
                       json={"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}).status_code)
elif act == "restore":
    print(requests.put(f"{API}/tracking/settings", headers=H("admin@acme-demo.in"),
                       json={"working_days": [0, 1, 2, 3, 4, 5], "start": "09:00", "end": "19:00", "missed_visit_grace_min": 60}).status_code)
elif act == "checkin":
    h = H("siddharth.joshi@acme-demo.in")
    print(requests.post(f"{API}/consent", headers=h, json={}).status_code)
    print(requests.post(f"{API}/attendance/check-in", headers=h, json={"lat": 19.1197, "lng": 72.8468, "accuracy": 15}).text[:200])
elif act == "meeting":
    print(json.dumps(requests.get(f"{API}/meetings/{sys.argv[2]}", headers=H(sys.argv[3] if len(sys.argv) > 3 else "sneha.patil@acme-demo.in")).json())[:1500])
