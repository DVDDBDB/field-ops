"""UI setup/cleanup for Phase 6 mobile checks (T1 iter 10). python ui_setup_phase6.py setup|cleanup"""
import asyncio
import json
import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
load_dotenv("/app/mobile/.env")
API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
STATE = "/tmp/ui_p6_state.json"


def login(e):
    d = requests.post(f"{API}/auth/login", json={"email": e, "password": "Demo@1234"}).json()
    return {"Authorization": "Bearer " + d["token"]}, d["user"]["id"]


def setup():
    sh, _ = login("sneha.patil@acme-demo.in")
    _, sid = login("siddharth.joshi@acme-demo.in")
    cat = requests.get(f"{API}/customers/meta", headers=sh).json()["categories"][0]
    cat = cat["name"] if isinstance(cat, dict) else cat
    c = requests.post(f"{API}/customers", headers=sh, json={"name": "TEST_ UI P6", "category": cat, "assigned_employee_id": sid,
                                                          "sites": [{"name": "Main", "address": "TEST_ UI road, Mumbai", "lat": 19.07, "lng": 72.87}]}).json()
    c = c.get("customer", c)
    def mk(date, t, pr="medium", unassigned=False):
        b = {"customer_id": c["id"], "site_id": c["sites"][0]["id"], "date": date, "start_time": t, "duration_min": 30, "priority": pr,
             "purpose": "TEST_ ui", "confirm_overlap": True, "unassigned": unassigned}
        if not unassigned:
            b["employee_id"] = sid
        r = requests.post(f"{API}/meetings", headers=sh, json=b)
        assert r.status_code == 201, r.text
        m = r.json(); return m.get("meeting", m)["id"]
    rep = mk("2027-03-10", "10:00")
    urg = mk("today", "23:00", "urgent", unassigned=True) if False else None
    from datetime import datetime, timedelta, timezone
    today = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
    urg = mk(today, "22:30", "urgent", unassigned=True)
    r = requests.post(f"{API}/meetings/{urg}/assign", headers=sh, json={"employee_id": sid, "assign_anyway": True})
    print("assign", r.status_code, r.text[:200])
    st = {"customer": c["id"], "meetings": [rep, urg], "report": rep, "urgent": urg, "sid": sid}
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st))


def cleanup():
    st = json.load(open(STATE))
    from bson import ObjectId
    from motor.motor_asyncio import AsyncIOMotorClient
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

    async def run():
        ids = [ObjectId(i) for i in st["meetings"]]
        print("meetings", (await db.meetings.delete_many({"_id": {"$in": ids}})).deleted_count)
        print("files", (await db.files.delete_many({"owner_id": {"$in": st["meetings"]}})).deleted_count)
        print("customer", (await db.customers.delete_one({"_id": ObjectId(st["customer"])})).deleted_count)
        print("notifs", (await db.notifications.delete_many({"link.id": {"$in": st["meetings"]}})).deleted_count)
        await db.users.update_one({"email": "siddharth.joshi@acme-demo.in"}, {"$unset": {"theme": ""}})
    asyncio.run(run())


if __name__ == "__main__":
    setup() if sys.argv[1] == "setup" else cleanup()
