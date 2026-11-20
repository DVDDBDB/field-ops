"""Phase 8 workforce ops helpers: holidays, leave balances, breaks, expense rates (REQ-342..363).

Leave balances are always computed from approved requests (never stored), so approve/reject/cancel
sequences can't drift (Q-61). Travel allowance = GPS km × the rate snapshot at claim time (Q-60).
"""
from datetime import date as date_cls, datetime, timedelta
from typing import Optional

from core.db import db
from core.models import Company, utcnow
from services import geo
from services import tracking as tr

DEFAULT_LEAVE_TYPES = [("casual", "Casual", 12), ("sick", "Sick", 8), ("earned", "Earned", 15), ("unpaid", "Unpaid", None)]
EXPENSE_TYPES = ["Travel allowance", "Fuel", "Food", "Lodging", "Parking/Toll", "Other"]
BREAK_KINDS = ["Lunch", "Tea", "Other"]


def fmt(d: str) -> str:
    return date_cls.fromisoformat(d).strftime("%d %b")


def days_between(a: str, b: str) -> list[str]:
    x, y = date_cls.fromisoformat(a), date_cls.fromisoformat(b)
    return [(x + timedelta(days=i)).isoformat() for i in range((y - x).days + 1)]


async def ensure_leave_types(company_id: str) -> None:
    if await db.leave_types.count_documents({"company_id": company_id}):
        return
    await db.leave_types.insert_many([{"company_id": company_id, "key": k, "name": n, "quota": q, "active": True, "created_at": utcnow()}
                                      for k, n, q in DEFAULT_LEAVE_TYPES])


async def is_holiday(company: Company, d: str, branch_id: Optional[str] = None) -> Optional[dict]:
    flt = {"company_id": company.id, "date": d, "$or": [{"branch_ids": []}, {"branch_ids": {"$exists": False}}]}
    if branch_id:
        flt["$or"].append({"branch_ids": branch_id})
    return await db.holidays.find_one(flt)


async def is_working_day(company: Company, d: str, branch_id: Optional[str] = None) -> bool:
    return date_cls.fromisoformat(d).weekday() in tr.settings_for(company)["working_days"] and not await is_holiday(company, d, branch_id)


async def on_leave(user_id: str, d: str) -> Optional[dict]:
    return await db.leave_requests.find_one({"user_id": user_id, "status": "approved", "from": {"$lte": d}, "to": {"$gte": d}})


async def leave_user_ids(company_id: str, d: str) -> set[str]:
    return {r["user_id"] async for r in db.leave_requests.find({"company_id": company_id, "status": "approved", "from": {"$lte": d}, "to": {"$gte": d}},
                                                             {"user_id": 1})}


async def count_days(company: Company, user: dict, a: str, b: str, half: Optional[str]) -> float:
    if half:
        return 0.5
    n = 0
    for d in days_between(a, b):
        if await is_working_day(company, d, user.get("branch_id")):
            n += 1
    return float(n)


async def balances(company_id: str, user_id: str, year: int) -> list[dict]:
    await ensure_leave_types(company_id)
    used: dict = {}
    pending: dict = {}
    async for r in db.leave_requests.find({"user_id": user_id, "status": {"$in": ["approved", "pending"]}, "from": {"$regex": f"^{year}-"}}):
        tgt = used if r["status"] == "approved" else pending
        tgt[r["type_key"]] = tgt.get(r["type_key"], 0) + r["days"]
    out = []
    async for t in db.leave_types.find({"company_id": company_id, "active": True}).sort("created_at", 1):
        q = t.get("quota")
        u = used.get(t["key"], 0)
        out.append({"key": t["key"], "name": t["name"], "quota": q, "used": u, "pending": pending.get(t["key"], 0),
                    "remaining": None if q is None else q - u})
    return out


# ---------------- Breaks ----------------
def open_break(att: Optional[dict]) -> Optional[dict]:
    b = (att or {}).get("breaks") or []
    return b[-1] if b and not b[-1].get("end") else None


def break_minutes(att: Optional[dict], now: Optional[datetime] = None) -> int:
    now = now or utcnow()
    total = 0
    for b in (att or {}).get("breaks") or []:
        total += int(((b.get("end") or now) - b["start"]).total_seconds() // 60)
    return total


def net_minutes(att: dict, end: datetime) -> int:
    """REQ-352: check-in → check-out minus breaks."""
    gross = int((end - att["check_in"]["at"]).total_seconds() // 60)
    return max(0, gross - break_minutes(att, end))


# ---------------- Expenses ----------------
def rate_for(company: Company, mode: str) -> float:
    rates = tr.settings_for(company)["expense_rates"]
    return float(rates["car" if mode == "car" else "two_wheeler"])


def policy_limit(company: Company, type_: str) -> Optional[float]:
    v = tr.settings_for(company)["expense_limits"].get(type_)
    return float(v) if v not in (None, "") else None


async def tracked_km(company: Company, user_id: str, d: str) -> Optional[float]:
    pts = [p for p in await tr.day_points(user_id, company.timezone, d) if not p.get("is_mock")]
    if not pts:
        return None
    return tr.summarize(pts, tr.settings_for(company))["distance_km"]


def expense_out(e: dict, tz: str) -> dict:
    return {"id": str(e["_id"]), "employee": {"id": e["user_id"], "name": e["user_name"]}, "type": e["type"], "date": e["date"],
            "amount": e["amount"], "approved_amount": e.get("approved_amount"), "km": e.get("km"), "rate": e.get("rate"),
            "travel_mode": e.get("travel_mode"), "receipt_file_id": e.get("receipt_file_id"), "meeting_id": e.get("meeting_id"),
            "notes": e.get("notes", ""), "status": e["status"], "over_limit": bool(e.get("over_limit")), "limit": e.get("limit"),
            "comment": e.get("comment"), "reduce_reason": e.get("reduce_reason"), "decided_by": e.get("decided_by"),
            "paid_ref": e.get("paid_ref"), "paid_date": e.get("paid_date"), "is_demo": bool(e.get("is_demo")),
            "created_at": e["created_at"].isoformat(), "time": geo.hhmm(tz, e["created_at"])}


def leave_out(r: dict) -> dict:
    return {"id": str(r["_id"]), "employee": {"id": r["user_id"], "name": r["user_name"]}, "type_key": r["type_key"], "type": r["type_name"],
            "from": r["from"], "to": r["to"], "half_day": r.get("half_day"), "days": r["days"], "reason": r.get("reason", ""),
            "status": r["status"], "comment": r.get("comment"), "decided_by": r.get("decided_by"), "is_demo": bool(r.get("is_demo")),
            "label": f"{r['type_name']} · {fmt(r['from'])}" + ("" if r["from"] == r["to"] else f" – {fmt(r['to'])}") +
                     (" (half day)" if r.get("half_day") else "")}
