from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo, available_timezones

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, require_roles, scoped, to_oid
from core.models import ADMIN, FE, RM, SA, SUP, User, utcnow
from routers.auth import company_out
from routers.org import regions_for
from services import audit, geo
from services import permissions as perms
from services.people import bad, serialize_user, serialize_users

router = APIRouter(tags=["company"])

COMMON_TIMEZONES = [
    "Asia/Kolkata", "Asia/Dubai", "Asia/Singapore", "Asia/Dhaka", "Asia/Kathmandu", "Asia/Colombo",
    "Asia/Riyadh", "Europe/London", "Europe/Berlin", "America/New_York", "America/Los_Angeles",
    "Australia/Sydney", "UTC",
]
CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "SGD", "AUD", "SAR", "BDT", "NPR", "LKR"]


class CompanyUpdateIn(BaseModel):
    name: Optional[str] = None
    timezone: Optional[str] = None
    currency: Optional[str] = None


class PermissionIn(BaseModel):
    enabled: bool


# ---------------- Company ----------------
@router.get("/company")
async def get_company(ctx: Ctx = Depends(get_ctx)):
    return company_out(ctx.company)


@router.get("/company/options")
async def company_options(ctx: Ctx = Depends(get_ctx)):
    return {"timezones": COMMON_TIMEZONES, "currencies": CURRENCIES}


@router.patch("/company")
async def update_company(body: CompanyUpdateIn, ctx: Ctx = Depends(get_ctx)):
    if ctx.role != SA:
        raise perms.forbid("Only a Super Admin can edit company settings")
    update: dict = {}
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise bad("Enter a company name")
        update["name"] = name
    if body.timezone is not None:
        if body.timezone not in available_timezones():
            raise bad("Choose a valid timezone")
        update["timezone"] = body.timezone
    if body.currency is not None:
        cur = body.currency.strip().upper()
        if cur not in CURRENCIES:
            raise bad("Choose a supported currency")
        update["currency"] = cur
    before = {k: getattr(ctx.company, k) for k in update}
    update = {k: v for k, v in update.items() if before[k] != v}
    if update:
        await db.companies.update_one({"_id": to_oid(ctx.company_id)}, {"$set": {**update, "updated_at": utcnow()}})
        await audit.record(ctx.company_id, audit.COMPANY_UPDATED, actor=ctx.actor(),
                           target={"type": "company", "id": ctx.company_id, "name": update.get("name", ctx.company.name)},
                           before={k: before[k] for k in update}, after=update)
        for k, v in update.items():
            setattr(ctx.company, k, v)
    return company_out(ctx.company)


# ---------------- Permissions ----------------
@router.get("/permissions")
async def get_permissions(ctx: Ctx = Depends(get_ctx)):
    if not perms.can_manage_permissions(ctx):
        raise perms.forbid("You don't have permission to manage permissions")
    return {"items": perms.list_for(ctx.company)}


@router.put("/permissions/{key}")
async def set_permission(key: str, body: PermissionIn, ctx: Ctx = Depends(get_ctx)):
    if not perms.can_manage_permissions(ctx):
        raise perms.forbid("You don't have permission to manage permissions")
    definition = perms.DEFINITIONS_BY_KEY.get(key)
    if not definition:
        raise bad("Permission not found", 404)
    if key == perms.ADMIN_MANAGE_PERMS and ctx.role != SA:
        raise perms.forbid("Only a Super Admin can change this setting")
    before = perms.is_enabled(ctx.company, key)
    if before != body.enabled:
        await db.companies.update_one({"_id": to_oid(ctx.company_id)},
                                      {"$set": {f"permissions.{key}": body.enabled, "updated_at": utcnow()}})
        ctx.company.permissions[key] = body.enabled
        await audit.record(ctx.company_id, audit.PERMISSION_CHANGED, actor=ctx.actor(),
                           target={"type": "permission", "id": key, "name": definition["label"]},
                           before={"enabled": before}, after={"enabled": body.enabled},
                           meta={"role": definition["role"]})
    return {"items": perms.list_for(ctx.company)}


# ---------------- Audit log ----------------
def _local(dt: datetime, tz: str) -> str:
    return dt.astimezone(ZoneInfo(tz)).strftime("%d %b %Y, %I:%M %p %Z")


@router.get("/audit/actions")
async def audit_actions(ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    return {"items": [{"key": k, "label": v} for k, v in audit.ACTION_LABELS.items()]}


@router.get("/audit")
async def list_audit(
    action: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    before_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    from_: Optional[str] = Query(None, alias="from"),
    to: Optional[str] = None,
    ctx: Ctx = Depends(require_roles(SA, ADMIN)),
):
    flt = audit_filter(ctx, action, actor_id, target_type, target_id, from_, to)
    if before_id:
        flt["_id"] = {"$lt": to_oid(before_id)}
    docs = await db.audit_logs.find(flt).sort([("created_at", -1), ("_id", -1)]).limit(limit).to_list(limit)
    items = audit_items(docs, ctx)
    return {"items": items, "next_before_id": items[-1]["id"] if len(items) == limit else None}


def audit_filter(ctx: Ctx, action, actor_id, target_type, target_id, from_, to) -> dict:
    flt = scoped(ctx)
    if action:
        flt["action"] = {"$in": action.split(",")} if "," in action else action
    if actor_id:
        flt["actor.id"] = actor_id
    if target_type:
        flt["target.type"] = target_type
    if target_id:
        flt["target.id"] = target_id
    if from_ or to:
        tz = ctx.company.timezone
        rng = {}
        try:
            if from_:
                rng["$gte"] = geo.day_bounds(tz, from_)[0]
            if to:
                rng["$lt"] = geo.day_bounds(tz, to)[1]
        except Exception:
            raise HTTPException(status_code=400, detail="Use YYYY-MM-DD dates")
        flt["created_at"] = rng
    return flt


@router.get("/audit/export")
async def export_audit(action: Optional[str] = None, actor_id: Optional[str] = None, target_type: Optional[str] = None,
                       target_id: Optional[str] = None, from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                       ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    import io
    from fastapi.responses import Response
    from openpyxl import Workbook
    docs = await db.audit_logs.find(audit_filter(ctx, action, actor_id, target_type, target_id, from_, to)).sort("created_at", -1).to_list(20000)
    wb = Workbook()
    ws = wb.active
    ws.title = "Audit log"
    ws.append([f"{ctx.company.name} — Audit log", f"Generated by {ctx.user.name}"])
    ws.append(["When", "Action", "Actor", "Target", "Target type", "Before", "After"])
    for i in audit_items(docs, ctx):
        ws.append([i["created_at_local"], i["action_label"], (i["actor"] or {}).get("name", i["actor_type"]), (i["target"] or {}).get("name"),
                   (i["target"] or {}).get("type"), str(i["before"] or ""), str(i["after"] or "")])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="audit-log.xlsx"'})


def audit_items(docs: list[dict], ctx: Ctx) -> list[dict]:
    return [
        {
            "id": str(d["_id"]),
            "action": d["action"],
            "action_label": audit.ACTION_LABELS.get(d["action"], d["action"]),
            "actor_type": d.get("actor_type", "user"),
            "actor": d.get("actor"),
            "target": d.get("target"),
            "before": d.get("before"),
            "after": d.get("after"),
            "meta": {k: v for k, v in (d.get("meta") or {}).items() if k != "ip"},
            "created_at": d["created_at"].isoformat(),
            "created_at_local": _local(d["created_at"], ctx.company.timezone),
        }
        for d in docs
    ]


# ---------------- Dashboard ----------------
@router.get("/dashboard")
async def dashboard(ctx: Ctx = Depends(get_ctx)):
    base = {"role": ctx.role, "company": company_out(ctx.company)}
    if ctx.role == FE:
        me = await serialize_user(ctx.company_id, ctx.user)
        return {
            **base,
            "kind": "employee",
            "profile": me,
            "primary_supervisor": me["manager"],
            "additional_supervisors": me["additional_supervisors"],
            "today": {"items": [], "empty_message": "Your visits will appear here"},
        }
    if ctx.role == SUP:
        flt = {
            "company_id": ctx.company_id,
            "role": FE,
            "status": "active",
            "$or": [{"manager_id": ctx.user_id}, {"additional_supervisor_ids": ctx.user_id}],
        }
        docs = await db.users.find(flt).sort("name", 1).to_list(1000)
        team = await serialize_users(ctx.company_id, [User.from_mongo(d) for d in docs])
        for t in team:
            t["relation"] = "primary" if t["manager_id"] == ctx.user_id else "additional"
        return {**base, "kind": "supervisor", "team_count": len(team), "team": team,
                "regions": await regions_for(ctx)}
    if ctx.role == RM:
        regions = await regions_for(ctx)
        return {
            **base,
            "kind": "regional_manager",
            "regions": regions,
            "supervisor_count": sum(r["supervisor_count"] for r in regions),
            "employee_count": sum(r["employee_count"] for r in regions),
        }
    counts = {r: 0 for r in (SA, ADMIN, RM, SUP, FE)}
    async for row in db.users.aggregate([
        {"$match": {"company_id": ctx.company_id, "status": "active"}},
        {"$group": {"_id": "$role", "n": {"$sum": 1}}},
    ]):
        counts[row["_id"]] = row["n"]
    total = sum(counts.values())
    unassigned = {
        "supervisor_count": await db.users.count_documents(scoped(ctx, {"role": SUP, "status": "active", "region_ids": {"$size": 0}})),
        "employee_count": await db.users.count_documents(scoped(ctx, {"role": FE, "status": "active", "region_ids": {"$size": 0}})),
    }
    inactive = await db.users.count_documents(scoped(ctx, {"status": "inactive"}))
    return {
        **base,
        "kind": "super_admin" if ctx.role == SA else "admin",
        "role_counts": counts,
        "total_users": total,
        "inactive_users": inactive,
        "regions": await regions_for(ctx),
        "unassigned": unassigned,
        "has_team": total > 1,
    }
