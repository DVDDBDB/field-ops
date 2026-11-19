"""Cleanup for iteration 7 TEST_ data: cancel Kavya's TEST_ meetings created by this run (by purpose + created ids) and stop their series."""
import os
import requests
from bson import ObjectId
from pymongo import MongoClient

B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
r = requests.post(f"{B}/auth/login", json={"email": "kavya.deshmukh@acme-demo.in", "password": "Demo@1234"}).json()
s = requests.Session()
s.headers["Authorization"] = f"Bearer {r['token']}"
env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
db = MongoClient(env["MONGO_URL"].strip('"'))[env["DB_NAME"].strip('"')]
first = ObjectId("6aff3d93bb84d83ec7640a81")
ids = [ObjectId("6aff3d3ebb84d83ec7640a49")]
rec = db.meetings.find_one({"_id": first})["recurrence_id"]
ids += [m["_id"] for m in db.meetings.find({"recurrence_id": rec, "status": "planned"})]
db.meeting_series.update_one({"_id": ObjectId(rec)}, {"$set": {"active": False}})
for i in ids:
    x = s.post(f"{B}/meetings/{i}/cancel", json={"reason": "TEST_ cleanup"})
    print(i, x.status_code)
