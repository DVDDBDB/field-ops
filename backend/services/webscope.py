"""Phase 6 shared helpers: AI feature toggles, date ranges, people filters (always inside Phase 1 scope)."""
from datetime import date as date_cls, timedelta
from typing import Optional

from fastapi import HTTPException

from core.db import db
from core.deps import Ctx, to_oid
from core.models import FE, Company, utcnow
from services import geo
from services import tracking as tr
from services.people import bad
from services.visibility import scope_filter

AI_FEATURES = {"why_order": "Why this order", "plan_ai": "Plan with AI", "dispatch_reason": "Dispatcher AI reason",
               "fill_ai": "Fill with AI", "follow_up_suggestions": "Follow-up suggestions",
               "ask_ai": "Ask AI", "assistant": "Supervisor Assistant", "predictive": "Predictive Alerts", "customer_insights": "Customer Insights",
               "ai_summaries": "AI summaries", "analytics_insights": "Analytics insights"}
AI_OFF = "This AI feature is turned off by your admin"
MAX_RANGE_DAYS = 93


def ai_features(company: Company) -> dict:
    cur = tr.settings_for(company).get("ai_features") or {}
    return {k: bool(cur.get(k, True)) for k in AI_FEATURES}


def ai_enabled(company: Company, key: str) -> bool:
    return ai_features(company)[key]


def require_ai(company: Company, key: str) -> None:
    if not ai_enabled(company, key):
        raise HTTPException(status_code=403, detail=AI_OFF)


def date_range(tz: str, range_: str = "today", from_: Optional[str] = None, to: Optional[str] = None) -> tuple[str, str]:
    today = date_cls.fromisoformat(geo.local_date(tz, utcnow()))
    if range_ == "today":
        return today.isoformat(), today.isoformat()
    if range_ == "week":
        start = today - timedelta(days=today.weekday())
        return start.isoformat(), (start + timedelta(days=6)).isoformat()
    if range_ == "month":
        start = today.replace(day=1)
        nxt = (start + timedelta(days=32)).replace(day=1)
        return start.isoformat(), (nxt - timedelta(days=1)).isoformat()
    if range_ == "custom":
        try:
            a, b = date_cls.fromisoformat(from_ or ""), date_cls.fromisoformat(to or "")
        except ValueError:
            raise bad("Choose a start and end date (YYYY-MM-DD)")
        if b < a:
            raise bad("The end date must be on or after the start date")
        if (b - a).days >= MAX_RANGE_DAYS:
            raise bad(f"Choose a range of up to {MAX_RANGE_DAYS} days")
        return a.isoformat(), b.isoformat()
    raise bad("Range must be today, week, month or custom")


def days_between(d0: str, d1: str) -> list[str]:
    a, b = date_cls.fromisoformat(d0), date_cls.fromisoformat(d1)
    return [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


async def people(ctx: Ctx, employee_id: Optional[str] = None, supervisor_id: Optional[str] = None, branch_id: Optional[str] = None,
                 department_id: Optional[str] = None, region_id: Optional[str] = None, roles: Optional[tuple] = (FE,),
                 include_inactive: bool = True) -> list[dict]:
    """Users inside the caller's scope (Phase 1 visibility) narrowed by the Phase 6 filters."""
    clauses = [await scope_filter(ctx), {"company_id": ctx.company_id}]
    if roles:
        clauses.append({"role": {"$in": list(roles)}})
    if employee_id:
        clauses.append({"_id": to_oid(employee_id)})
    if supervisor_id:
        clauses.append({"$or": [{"manager_id": supervisor_id}, {"additional_supervisor_ids": supervisor_id}]})
    if branch_id:
        clauses.append({"branch_id": branch_id})
    if department_id:
        clauses.append({"department_id": department_id})
    if region_id:
        clauses.append({"region_ids": region_id})
    if not include_inactive:
        clauses.append({"status": "active"})
    return await db.users.find({"$and": clauses}, {"password_hash": 0}).sort("name", 1).to_list(5000)


def narrowed(**f) -> bool:
    return any(v for v in f.values())
