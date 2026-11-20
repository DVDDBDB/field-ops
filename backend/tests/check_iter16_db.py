"""Iter16: dump report custom answers + files for TEST_ i16 meetings (verifies REQ-372 linkage/dedup)."""
import asyncio
import json
import os
import sys
from collections import Counter

from bson import ObjectId
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")
st = json.load(open("/tmp/iter16_state.json"))
idx = [int(x) for x in sys.argv[1:]] or [0, 1, 2]


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    for i in idx:
        mid = st["meetings"][i]
        m = await db.meetings.find_one({"_id": ObjectId(mid)})
        rep = m.get("report") or {}
        ans = (rep.get("custom") or {}).get("answers")
        files = [f async for f in db.files.find({"owner_type": "meeting", "owner_id": mid})]
        print(f"--- meeting[{i}] {mid} status={m['status']} arrival={'Y' if m.get('arrival') else 'N'} depart={'Y' if m.get('departure') else 'N'}"
              f" report_synced_later={rep.get('synced_later')} client_id={rep.get('client_id')}")
        print("answers:", ans)
        for f in files:
            print("  file", f["_id"], f["name"], f["kind"], "client_id=", f.get("client_id"), "synced_later=", f.get("synced_later"), "owner=", f["owner_id"])
        ids = {str(f["_id"]) for f in files}
        if ans:
            for k in ("photo", "sign"):
                v = ans.get(k)
                print(f"  {k}={v} 24hex={isinstance(v, str) and len(v) == 24} in_files={v in ids}")
        dup = [k for k, n in Counter(f.get("client_id") for f in files).items() if k and n > 1]
        print("  duplicate client_ids:", dup, "history reports:", sum(1 for h in m.get("history", []) if h.get("type") == "report"))

asyncio.run(main())
