"""Central "who can see whom" service.

Rules (all within one company):
- Super Admin / Admin: everyone.
- Regional Manager: supervisors in their regions + those supervisors' employees
  (primary or additional reports).
- Supervisor: field employees for whom they are primary or additional supervisor.
- Field Employee: only themselves.

Reused by people lists, org tree, dashboards now, and by live maps, meetings and
the AI chatbot in later phases (`visible_user_ids`).
"""
from fastapi import HTTPException

from core.db import db
from core.deps import Ctx, to_oid
from core.models import ADMIN, FE, RM, SA, SUP, User


async def supervisor_ids_in_regions(company_id: str, region_ids: list[str]) -> list[str]:
    if not region_ids:
        return []
    cursor = db.users.find(
        {"company_id": company_id, "role": SUP, "region_ids": {"$in": region_ids}}, {"_id": 1}
    )
    return [str(d["_id"]) async for d in cursor]


async def scope_filter(ctx: Ctx) -> dict:
    """Mongo filter for users the caller may see (excluding themselves for managers)."""
    base = {"company_id": ctx.company_id}
    if ctx.role in (SA, ADMIN):
        return base
    if ctx.role == SUP:
        return {**base, "role": FE, "$or": [{"manager_id": ctx.user_id}, {"additional_supervisor_ids": ctx.user_id}]}
    if ctx.role == RM:
        regions = ctx.user.region_ids
        sup_ids = await supervisor_ids_in_regions(ctx.company_id, regions)
        return {
            **base,
            "$or": [
                {"role": SUP, "region_ids": {"$in": regions}},
                {"role": FE, "manager_id": {"$in": sup_ids}},
                {"role": FE, "additional_supervisor_ids": {"$in": sup_ids}},
            ],
        }
    return {**base, "_id": to_oid(ctx.user_id)}  # field employee: self only


async def can_see(ctx: Ctx, user_id: str) -> bool:
    if user_id == ctx.user_id:
        return True
    if ctx.role == FE:
        return False
    flt = await scope_filter(ctx)
    return await db.users.count_documents({**flt, "_id": to_oid(user_id)}, limit=1) > 0


async def ensure_visible(ctx: Ctx, user_id: str) -> User:
    """404 if the id is not in the caller's company, 403 if out of scope."""
    doc = await db.users.find_one({"_id": to_oid(user_id), "company_id": ctx.company_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Person not found")
    if not await can_see(ctx, user_id):
        raise HTTPException(status_code=403, detail="This person is outside your team")
    return User.from_mongo(doc)


async def visible_user_ids(ctx: Ctx) -> list[str]:
    flt = await scope_filter(ctx)
    ids = [str(d["_id"]) async for d in db.users.find(flt, {"_id": 1})]
    if ctx.user_id not in ids:
        ids.append(ctx.user_id)
    return ids
