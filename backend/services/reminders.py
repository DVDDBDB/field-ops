"""Reminders job (every minute). Idempotent: one notification per follow-up/meeting + trigger (dedupe key)."""
from datetime import timedelta

from core.db import db
from core.models import Company, utcnow
from services import geo, notify
from services import tracking as tr

NEXT_VISIT_MIN = 30


async def run_company(company: Company) -> int:
    now = utcnow()
    tz = company.timezone
    lead = tr.settings_for(company)["follow_up_reminder_min"]
    sent = 0
    async for f in db.follow_ups.find({"company_id": company.id, "status": {"$in": ["open", "in_progress"]},
                                       "due_at": {"$gt": now, "$lte": now + timedelta(minutes=lead)}}):
        sent += await notify.send(company.id, f["responsible_id"], "follow_up_due",
                                  f"Follow-up due at {geo.hhmm(tz, f['due_at'])}: {f['customer_name']}", f.get("remarks", ""),
                                  link={"type": "follow_up", "id": str(f["_id"])},
                                  dedupe=f"fu-due:{f['_id']}:{f['due_at'].isoformat()}", tz=tz)
    async for f in db.follow_ups.find({"company_id": company.id, "status": {"$in": ["open", "in_progress"]},
                                       "due_at": {"$lte": now, "$gt": now - timedelta(days=7)}}):
        sent += await notify.send(company.id, f["responsible_id"], "follow_up_overdue", f"Follow-up overdue: {f['customer_name']}",
                                  f.get("remarks", ""), link={"type": "follow_up", "id": str(f["_id"])},
                                  dedupe=f"fu-over:{f['_id']}:{f['due_at'].isoformat()}", tz=tz)
    async for m in db.meetings.find({"company_id": company.id, "status": "planned", "employee_id": {"$ne": None},
                                     "start_at": {"$gt": now, "$lte": now + timedelta(minutes=NEXT_VISIT_MIN)}}):
        sent += await notify.send(company.id, m["employee_id"], "next_visit", f"Next visit at {m['start_time']}: {m['customer_name']}",
                                  m.get("purpose", ""), link={"type": "meeting", "id": str(m["_id"])},
                                  dedupe=f"mt-next:{m['_id']}:{m['start_at'].isoformat()}", tz=tz)
    return sent


async def run_all() -> int:
    total = 0
    async for doc in db.companies.find({}):
        total += await run_company(Company.from_mongo(doc))
    return total
