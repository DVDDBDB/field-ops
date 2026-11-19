# One-off cleanup of leftovers from an interrupted phase2 pytest run (same filters as the module teardown)
import sys
from datetime import datetime, timedelta, timezone

from dotenv import dotenv_values
from pymongo import MongoClient

ENV = dotenv_values("/app/backend/.env")
DB = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
START = datetime.fromisoformat(sys.argv[1]).replace(tzinfo=timezone.utc)
EMAILS = sys.argv[2].split(",")
uids = [str(u["_id"]) for u in DB.users.find({"email": {"$in": EMAILS}})]
print("points", DB.location_points.delete_many({"user_id": {"$in": uids}, "is_sample": {"$ne": True}, "received_at": {"$gte": START}}).deleted_count)
print("attendance", DB.attendance.delete_many({"user_id": {"$in": uids}, "is_sample": {"$ne": True}, "created_at": {"$gte": START}}).deleted_count)
print("consents", DB.consents.delete_many({"user_id": {"$in": uids}, "agreed_at": {"$gte": START}}).deleted_count)
print("timeline", DB.timeline_events.delete_many({"user_id": {"$in": uids}, "is_sample": {"$ne": True}, "at": {"$gte": START - timedelta(minutes=3)}}).deleted_count)
print("exceptions", DB.exceptions.delete_many({"user_id": {"$in": uids}, "created_at": {"$gte": START}}).deleted_count)
print("tracking_state", DB.tracking_state.delete_many({"user_id": {"$in": uids}}).deleted_count)
