# Iteration 5 UI retest helper (visit status refresh + pickers). usage: python ui_setup_iter5.py setup|cleanup|show <mid>
import json
import sys
from datetime import datetime, timedelta, timezone

import requests
from bson import ObjectId
from dotenv import dotenv_values
from pymongo import MongoClient

API = dotenv_values("/app/mobile/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
BENV = dotenv_values("/app/backend/.env")
MDB = MongoClient(BENV["MONGO_URL"])[BENV["DB_NAME"]]
STATE = "/tmp/iter5_state.json"
SID = "siddharth.joshi@acme-demo.in"


def H(email):
    return {"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': email, 'password': 'Demo@1234'}, timeout=30).json()['token']}"}


act = sys.argv[1]
if act == "setup":
    ha = H("admin@acme-demo.in")
    orig = requests.get(f"{API}/tracking/settings", headers=ha).json()
    uid = str(MDB.users.find_one({"email": SID})["_id"])
    st = {"orig": {k: orig[k] for k in ("working_days", "start", "end", "missed_visit_grace_min")}, "uid": uid,
          "had_consent": MDB.consents.count_documents({"user_id": uid}) > 0,
          "start": datetime.now(timezone.utc).isoformat()}
    json.dump(st, open(STATE, "w"))
    print("wide", requests.put(f"{API}/tracking/settings", headers=ha, json={"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}).status_code)
    h = H(SID)
    print("consent", requests.post(f"{API}/consent", headers=h, json={}).status_code)
    print("checkin", requests.post(f"{API}/attendance/check-in", headers=h, json={"lat": 19.1197, "lng": 72.8468, "accuracy": 15}).status_code)
    ms = requests.get(f"{API}/meetings", headers=h).json()
    for m in ms["items"]:
        print(m["id"], m["start_time"], m["status"], m["customer"]["name"], m["site"].get("lat"), m["site"].get("lng"), m["site"].get("radius_m"))
elif act == "show":
    m = MDB.meetings.find_one({"_id": ObjectId(sys.argv[2])})
    print(m["status"], m.get("arrival", {}) and m["arrival"].get("at"), len(m.get("history", [])), [h["type"] for h in m.get("history", [])])
elif act == "cleanup":
    st = json.load(open(STATE))
    start = datetime.fromisoformat(st["start"])
    uid = st["uid"]
    print("restore", requests.put(f"{API}/tracking/settings", headers=H("admin@acme-demo.in"), json=st["orig"]).status_code)
    for mid in sys.argv[2:]:  # demo meetings to reset to planned
        m = MDB.meetings.find_one({"_id": ObjectId(mid)})
        hist = [h for h in m.get("history", []) if h["type"] not in ("arrived", "departed", "report")]
        MDB.meetings.update_one({"_id": m["_id"]}, {"$set": {"status": "planned", "history": hist},
                                                    "$unset": {"arrival": "", "departure": "", "report": ""}})
        print("reset", mid)
    print("att", MDB.attendance.delete_many({"user_id": uid, "is_sample": {"$ne": True}, "created_at": {"$gte": start}}).deleted_count)
    if not st["had_consent"]:
        print("consent", MDB.consents.delete_many({"user_id": uid, "agreed_at": {"$gte": start}}).deleted_count)
    print("tl", MDB.timeline_events.delete_many({"user_id": uid, "is_sample": {"$ne": True}, "at": {"$gte": start - timedelta(minutes=3)}}).deleted_count)
    print("ts", MDB.tracking_state.delete_many({"user_id": uid}).deleted_count)
    tm = list(MDB.meetings.find({"created_at": {"$gte": start}, "is_demo": False, "purpose": {"$regex": "^TEST"}}, {"_id": 1}))
    ids = [str(x["_id"]) for x in tm]
    print("test meetings", ids, MDB.meetings.delete_many({"_id": {"$in": [x["_id"] for x in tm]}}).deleted_count)
    print("fus", MDB.follow_ups.delete_many({"created_at": {"$gte": start}, "is_demo": False, "remarks": {"$regex": "^TEST"}}).deleted_count)
    print("location_points", MDB.location_points.delete_many({"user_id": uid, "is_sample": False, "received_at": {"$gte": start}}).deleted_count if "location_points" in MDB.list_collection_names() else 0)
