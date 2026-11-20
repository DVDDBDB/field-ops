import re
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, to_oid
from core.models import ADMIN, ALLOWED_MANAGER_ROLES, FE, RM, ROLE_LABELS, ROLE_RANK, SA, SUP, Role, User, utcnow
from core.security import hash_password, new_temp_password
from services import audit
from services import permissions as perms
from services.people import (
    active_super_admin_count,
    actor_can,
    bad,
    can_flags,
    default_manager,
    email_taken,
    normalize_email,
    normalize_phone,
    reporting_snapshot,
    serialize_user,
    serialize_users,
    snapshot,
    team_count,
    validate_structure,
)
from services.visibility import can_see, ensure_visible, scope_filter

router = APIRouter(prefix="/users", tags=["people"])

NEED_SUPER_ADMIN = "A company needs at least one Super Admin"


class CreateUserIn(BaseModel):
    name: str
    email: str
    phone: Optional[str] = None
    employee_code: Optional[str] = None
    role: Role
    region_ids: list[str] = []
    manager_id: Optional[str] = None
    additional_supervisor_ids: list[str] = []
    branch_id: Optional[str] = None
    department_id: Optional[str] = None


async def check_units(ctx: Ctx, branch_id: Optional[str], department_id: Optional[str]) -> None:
    if branch_id and not await db.branches.find_one({"_id": to_oid(branch_id), "company_id": ctx.company_id}):
        raise bad("Choose a branch from this company")
    if department_id and not await db.departments.find_one({"_id": to_oid(department_id), "company_id": ctx.company_id}):
        raise bad("Choose a department from this company")


class UpdateUserIn(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    employee_code: Optional[str] = None
    role: Optional[Role] = None
    region_ids: Optional[list[str]] = None
    manager_id: Optional[str] = None
    additional_supervisor_ids: Optional[list[str]] = None
    branch_id: Optional[str] = None
    department_id: Optional[str] = None
    travel_mode: Optional[str] = None  # two_wheeler | car (travel allowance rate)


class ReassignIn(BaseModel):
    primary_supervisor_id: str
    additional_supervisor_ids: Optional[list[str]] = None


def _role_value(role) -> str:
    return role.value if isinstance(role, Role) else role


@router.get("")
async def list_users(
    q: Optional[str] = None,
    role: Optional[Role] = None,
    region_id: Optional[str] = None,
    status: Optional[str] = Query(None, pattern="^(active|inactive)$"),
    branch_id: Optional[str] = None,
    department_id: Optional[str] = None,
    supervisor_id: Optional[str] = None,
    limit: int = Query(200, ge=1, le=500),
    ctx: Ctx = Depends(get_ctx),
):
    flt = await scope_filter(ctx)
    clauses = [flt]
    if ctx.role != FE:
        clauses.append({"_id": {"$ne": to_oid(ctx.user_id)}})
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        clauses.append({"$or": [{"name": rx}, {"email": rx}, {"employee_code": rx}]})
    if role:
        clauses.append({"role": _role_value(role)})
    if region_id:
        clauses.append({"region_ids": region_id})
    if status:
        clauses.append({"status": status})
    if branch_id:
        clauses.append({"branch_id": branch_id})
    if department_id:
        clauses.append({"department_id": department_id})
    if supervisor_id:
        clauses.append({"$or": [{"manager_id": supervisor_id}, {"additional_supervisor_ids": supervisor_id}]})
    docs = await db.users.find({"$and": clauses}).sort("name", 1).to_list(limit)
    users = [User.from_mongo(d) for d in docs]
    items = await serialize_users(ctx.company_id, users)
    if ctx.role == SUP:
        for item in items:
            item["relation"] = "primary" if item["manager_id"] == ctx.user_id else "additional"
    return {"items": items, "count": len(items)}


@router.get("/eligible-managers")
async def eligible_managers(role: Role, ctx: Ctx = Depends(get_ctx)):
    """People the caller may pick as primary manager / supervisor for a user of `role`."""
    role = _role_value(role)
    wanted = ALLOWED_MANAGER_ROLES[role]
    if not wanted:
        return {"items": []}
    flt = await scope_filter(ctx)
    docs = await db.users.find({"$and": [flt, {"role": {"$in": wanted}, "status": "active"}]}).to_list(500)
    users = [User.from_mongo(d) for d in docs]
    if ctx.role in wanted and all(u.id != ctx.user_id for u in users):
        users.append(ctx.user)
    users.sort(key=lambda u: (-ROLE_RANK[u.role], u.name))
    return {"items": await serialize_users(ctx.company_id, users)}


@router.get("/{user_id}")
async def get_user(user_id: str, ctx: Ctx = Depends(get_ctx)):
    user = await ensure_visible(ctx, user_id)
    data = await serialize_user(ctx.company_id, user)
    data["team_count"] = await team_count(ctx.company_id, user.id) if user.role != FE else 0
    data["can"] = can_flags(ctx, user)
    return data


@router.post("", status_code=201)
async def create_user(body: CreateUserIn, ctx: Ctx = Depends(get_ctx)):
    role = _role_value(body.role)
    allowed_roles = perms.creatable_roles(ctx)
    if not allowed_roles:
        raise perms.forbid("You don't have permission to add people")
    if role not in allowed_roles:
        raise perms.forbid(f"You can't add a {ROLE_LABELS[role]}")
    name = body.name.strip()
    if not name:
        raise bad("Enter a name")
    email = normalize_email(body.email)
    phone = normalize_phone(body.phone)
    if await email_taken(email):
        raise bad("A user with this email already exists", 409)
    manager_id = body.manager_id or None
    additional = body.additional_supervisor_ids
    if ctx.role == SUP:
        manager_id = ctx.user_id
        if additional:
            raise perms.forbid("Only managers can add additional supervisors")
    if not manager_id and role != FE:
        manager_id = await default_manager(ctx, role)
    structure = await validate_structure(
        ctx, role=role, manager_id=manager_id, region_ids=body.region_ids, additional_ids=additional
    )
    await check_units(ctx, body.branch_id, body.department_id)
    temp_password = new_temp_password()
    user = User(
        branch_id=body.branch_id or None,
        department_id=body.department_id or None,
        company_id=ctx.company_id,
        name=name,
        email=email,
        phone=phone,
        employee_code=(body.employee_code or "").strip() or None,
        role=role,
        password_hash=hash_password(temp_password),
        must_change_password=True,
        created_by=ctx.user_id,
        **structure,
    )
    try:
        res = await db.users.insert_one(user.to_mongo())
    except Exception:
        raise bad("A user with this email already exists", 409)
    user.id = str(res.inserted_id)
    after = snapshot(user)
    after.update(await reporting_snapshot(ctx.company_id, user))
    await audit.record(ctx.company_id, audit.USER_CREATED, actor=ctx.actor(), target=audit.user_ref(user), after=after)
    data = await serialize_user(ctx.company_id, user)
    return {"user": data, "temporary_password": temp_password}


async def _guard_super_admin(ctx: Ctx, target: User, removing: bool) -> None:
    """Protect the last Super Admin; only Super Admins manage Super Admins."""
    if target.role != SA:
        return
    if removing and target.status == "active" and await active_super_admin_count(ctx.company_id) <= 1:
        raise bad(NEED_SUPER_ADMIN)
    if ctx.role != SA:
        raise perms.forbid("Only a Super Admin can change a Super Admin's account")


@router.patch("/{user_id}")
async def update_user(user_id: str, body: UpdateUserIn, ctx: Ctx = Depends(get_ctx)):
    target = await ensure_visible(ctx, user_id)
    changes = body.model_dump(exclude_unset=True)
    if "role" in changes and changes["role"] is not None:
        changes["role"] = _role_value(changes["role"])
    if changes.get("role") == target.role:
        changes.pop("role")
    if not changes:
        return await get_user(user_id, ctx)

    structural = {"role", "region_ids", "manager_id", "additional_supervisor_ids"} & changes.keys()
    if "role" in changes:
        await _guard_super_admin(ctx, target, removing=True)
        if not actor_can(ctx, target, "change_role"):
            raise perms.forbid("You can't change this person's role")
        if changes["role"] == SA and ctx.role != SA:
            raise perms.forbid("Only a Super Admin can grant the Super Admin role")
        if ctx.role == ADMIN and changes["role"] not in perms.creatable_roles(ctx):
            raise perms.forbid("You can't assign this role")
        n = await team_count(ctx.company_id, target.id)
        if n and ROLE_RANK[changes["role"]] < ROLE_RANK[target.role]:
            raise bad(f"Reassign this person's {n} team members before changing their role")
    elif target.role == SA:
        await _guard_super_admin(ctx, target, removing=False)

    if not actor_can(ctx, target, "edit"):
        raise perms.forbid("You don't have permission to edit this person")
    if ctx.role == SUP and (structural or "email" in changes or {"branch_id", "department_id"} & changes.keys()):
        raise perms.forbid("Supervisors can only edit name, phone and employee code")
    if target.id == ctx.user_id and structural:
        raise perms.forbid("You can't change your own role or reporting line")

    update: dict = {}
    if "name" in changes:
        name = (changes["name"] or "").strip()
        if not name:
            raise bad("Enter a name")
        update["name"] = name
    if "email" in changes:
        email = normalize_email(changes["email"])
        if await email_taken(email, exclude_id=target.id):
            raise bad("A user with this email already exists", 409)
        update["email"] = email
    if "phone" in changes:
        update["phone"] = normalize_phone(changes["phone"])
    if "employee_code" in changes:
        update["employee_code"] = (changes["employee_code"] or "").strip() or None
    if "travel_mode" in changes:
        if changes["travel_mode"] not in ("two_wheeler", "car"):
            raise bad("Vehicle must be two_wheeler or car")
        update["travel_mode"] = changes["travel_mode"]
    if {"branch_id", "department_id"} & changes.keys():
        await check_units(ctx, changes.get("branch_id"), changes.get("department_id"))
        for k in ("branch_id", "department_id"):
            if k in changes:
                update[k] = changes[k] or None
    if structural:
        role = changes.get("role", target.role)
        manager_id = changes["manager_id"] if "manager_id" in changes else target.manager_id
        if "role" in changes and "manager_id" not in changes:
            manager_id = None if role == SA else manager_id
        structure = await validate_structure(
            ctx,
            role=role,
            manager_id=manager_id,
            region_ids=changes.get("region_ids", target.region_ids) or [],
            additional_ids=changes.get("additional_supervisor_ids", target.additional_supervisor_ids) or [],
            user_id=target.id,
        )
        update.update(structure)
        if "role" in changes:
            update["role"] = role

    before = snapshot(target)
    before_reporting = await reporting_snapshot(ctx.company_id, target)
    update["updated_at"] = utcnow()
    await db.users.update_one({"_id": to_oid(target.id)}, {"$set": update})
    updated = User.from_mongo(await db.users.find_one({"_id": to_oid(target.id)}))
    after = snapshot(updated)
    changed = {k for k in after if after[k] != before[k]}
    if changed:
        reporting_changed = bool({"manager_id", "additional_supervisor_ids"} & changed)
        after_reporting = await reporting_snapshot(ctx.company_id, updated)
        await audit.record(
            ctx.company_id,
            audit.USER_REASSIGNED if reporting_changed and changed <= {"manager_id", "additional_supervisor_ids", "region_ids"}
            else audit.USER_EDITED,
            actor=ctx.actor(),
            target=audit.user_ref(updated),
            before={**{k: before[k] for k in changed}, **(before_reporting if reporting_changed else {})},
            after={**{k: after[k] for k in changed}, **(after_reporting if reporting_changed else {})},
        )
    return await get_user(user_id, ctx)


@router.post("/{user_id}/reassign")
async def reassign(user_id: str, body: ReassignIn, ctx: Ctx = Depends(get_ctx)):
    target = await ensure_visible(ctx, user_id)
    if target.role != FE:
        raise bad("Only field employees can be reassigned between supervisors")
    if not actor_can(ctx, target, "reassign"):
        raise perms.forbid("You don't have permission to reassign people")
    new_primary = body.primary_supervisor_id
    sup_doc = await db.users.find_one({"_id": to_oid(new_primary), "company_id": ctx.company_id})
    if not sup_doc:
        raise bad("Supervisor not found", 404)
    if ctx.role == RM and not await can_see(ctx, new_primary):
        raise perms.forbid("This supervisor is outside your regions")
    additional = body.additional_supervisor_ids
    if additional is None:
        additional = [s for s in target.additional_supervisor_ids if s != new_primary]
    structure = await validate_structure(
        ctx,
        role=FE,
        manager_id=new_primary,
        region_ids=list(sup_doc.get("region_ids", [])[:1]),
        additional_ids=additional,
        user_id=target.id,
    )
    before = await reporting_snapshot(ctx.company_id, target)
    await db.users.update_one({"_id": to_oid(target.id)}, {"$set": {**structure, "updated_at": utcnow()}})
    updated = User.from_mongo(await db.users.find_one({"_id": to_oid(target.id)}))
    after = await reporting_snapshot(ctx.company_id, updated)
    if before != after:
        await audit.record(ctx.company_id, audit.USER_REASSIGNED, actor=ctx.actor(), target=audit.user_ref(updated),
                           before=before, after=after)
    return await get_user(user_id, ctx)


@router.post("/{user_id}/deactivate")
async def deactivate(user_id: str, ctx: Ctx = Depends(get_ctx)):
    target = await ensure_visible(ctx, user_id)
    if target.id == ctx.user_id:
        raise bad("You can't deactivate your own account")
    await _guard_super_admin(ctx, target, removing=True)
    if not actor_can(ctx, target, "deactivate"):
        raise perms.forbid("You don't have permission to deactivate this person")
    if target.status != "active":
        return await get_user(user_id, ctx)
    n = await team_count(ctx.company_id, target.id)
    if n:
        raise bad(f"Reassign this person's {n} team members before deactivating", 409)
    await db.users.update_one({"_id": to_oid(target.id)}, {"$set": {"status": "inactive", "updated_at": utcnow()}})
    ended = await db.sessions.delete_many({"user_id": target.id})
    await db.push_tokens.delete_many({"user_id": target.id})
    await audit.record(ctx.company_id, audit.USER_DEACTIVATED, actor=ctx.actor(), target=audit.user_ref(target),
                       before={"status": "active"}, after={"status": "inactive"},
                       meta={"sessions_ended": ended.deleted_count})
    return await get_user(user_id, ctx)


@router.post("/{user_id}/reactivate")
async def reactivate(user_id: str, ctx: Ctx = Depends(get_ctx)):
    target = await ensure_visible(ctx, user_id)
    if target.role == SA and ctx.role != SA:
        raise perms.forbid("Only a Super Admin can change a Super Admin's account")
    if not actor_can(ctx, target, "deactivate"):
        raise perms.forbid("You don't have permission to reactivate this person")
    if target.status == "active":
        return await get_user(user_id, ctx)
    await db.users.update_one({"_id": to_oid(target.id)}, {"$set": {"status": "active", "updated_at": utcnow()}})
    await audit.record(ctx.company_id, audit.USER_REACTIVATED, actor=ctx.actor(), target=audit.user_ref(target),
                       before={"status": "inactive"}, after={"status": "active"})
    return await get_user(user_id, ctx)


@router.post("/{user_id}/reset-password")
async def reset_password(user_id: str, ctx: Ctx = Depends(get_ctx)):
    target = await ensure_visible(ctx, user_id)
    if target.id == ctx.user_id:
        raise bad("Use Change password on your profile instead")
    if target.role == SA and ctx.role != SA:
        raise perms.forbid("Only a Super Admin can change a Super Admin's account")
    if not actor_can(ctx, target, "reset_password"):
        raise perms.forbid("You don't have permission to reset this password")
    temp_password = new_temp_password()
    await db.users.update_one(
        {"_id": to_oid(target.id)},
        {"$set": {"password_hash": hash_password(temp_password), "must_change_password": True,
                  "failed_login_count": 0, "locked_until": None, "updated_at": utcnow()}},
    )
    ended = await db.sessions.delete_many({"user_id": target.id})
    await audit.record(ctx.company_id, audit.PASSWORD_RESET, actor=ctx.actor(), target=audit.user_ref(target),
                       before={"must_change_password": target.must_change_password},
                       after={"must_change_password": True}, meta={"sessions_ended": ended.deleted_count})
    return {"temporary_password": temp_password}
