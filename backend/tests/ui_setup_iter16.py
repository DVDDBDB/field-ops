"""Iter16 (REQ-372) UI setup/cleanup: TEST_ field employee under Arjun, checked in, 3 TEST_ Installation meetings (2 arrived).
Usage: python ui_setup_iter16.py setup | cleanup"""
import asyncio
import json
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
load_dotenv("/app/mobile/.env")
B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
STATE = "/tmp/iter16_state.json"


def tok(email, pw="Demo@1234"):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def setup():
    admin, arjun = tok("admin@acme-demo.in"), tok("arjun.singh@acme-demo.in")
    me = requests.get(f"{B}/auth/me", headers=arjun).json()["user"]
    email = f"test_i16_{uuid.uuid4().hex[:6]}@example.com"
    r = requests.post(f"{B}/users", headers=admin, json={"name": "TEST_ I16 Emp", "email": email, "role": "field_employee",
                                                          "region_ids": me.get("region_ids", []), "manager_id": me["id"]})
    assert r.status_code in (200, 201), r.text
    uid, tmp = r.json()["user"]["id"], r.json()["temporary_password"]
    h = tok(email, tmp)
    requests.post(f"{B}/auth/change-password", headers=h, json={"current_password": tmp, "new_password": "TestI16@12345"})
    h = tok(email, "TestI16@12345")
    requests.post(f"{B}/consent", headers=h, json={})
    ci = requests.post(f"{B}/attendance/check-in", headers=h, json={"lat": 28.6315, "lng": 77.2167, "accuracy": 10, "is_mock": False})
    assert ci.status_code in (200, 201), ci.text
    inst = next(t for t in requests.get(f"{B}/task-types", headers=admin).json()["items"] if t["name"].startswith("Installation"))
    cust = requests.get(f"{B}/customers?q=Jangpura", headers=arjun).json()
    c = (cust["items"] if isinstance(cust, dict) else cust)[0]
    site = requests.get(f"{B}/customers/{c['id']}", headers=arjun).json()["sites"][0]
    mids = []
    for i, mins in enumerate((60, 120, 180)):
        start = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30 + mins)).strftime("%H:%M")
        body = {"customer_id": c["id"], "site_id": site["id"], "purpose": f"TEST_ i16 install {i}", "date": date.today().isoformat(),
                "start_time": start, "duration_min": 30, "employee_id": uid, "confirm_overlap": True}
        if i < 2:
            body["task_type_id"] = inst["id"]
        m = requests.post(f"{B}/meetings", headers=arjun, json=body)
        assert m.status_code == 201, m.text
        mids.append(m.json()["id"])
    for mid in mids[:2]:
        a = requests.post(f"{B}/meetings/{mid}/arrive", headers=h, json={"lat": site["lat"], "lng": site["lng"], "accuracy": 10})
        assert a.status_code == 200, a.text
    st = {"uid": uid, "email": email, "pw": "TestI16@12345", "meetings": mids, "site": site, "customer": c["name"]}
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st, indent=1))


def cleanup():
    from bson import ObjectId
    from motor.motor_asyncio import AsyncIOMotorClient
    st = json.load(open(STATE))

    async def clean():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        for mid in st["meetings"]:
            print("meeting", (await db.meetings.delete_one({"_id": ObjectId(mid)})).deleted_count)
            print("files", (await db.files.delete_many({"owner_type": "meeting", "owner_id": mid})).deleted_count)
            print("notif", (await db.notifications.delete_many({"$or": [{"meeting_id": mid}, {"data.meeting_id": mid}]})).deleted_count)
            await db.audit_logs.delete_many({"target_id": mid}) if "audit_logs" in await db.list_collection_names() else None
        uid = st["uid"]
        for col in ("attendance", "sessions", "location_points", "consents", "notifications"):
            await db[col].delete_many({"user_id": uid})
        await db.users.delete_one({"_id": ObjectId(uid)})
        print("cleaned user", uid)
    asyncio.run(clean())


if __name__ == "__main__":
    setup() if sys.argv[1] == "setup" else cleanup()
