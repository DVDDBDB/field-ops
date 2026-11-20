"""People domain helpers: serialization, validation, hierarchy rules."""
import re
from typing import Optional

from fastapi import HTTPException

from core.db import db
from core.deps import Ctx, to_oid
from core.models import ADMIN, ALLOWED_MANAGER_ROLES, FE, RM, ROLE_LABELS, SA, SUP, User
from services import permissions as perms
from services.visibility import can_see

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")


def bad(detail: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail=detail)


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise bad("Enter a valid email address")
    return email


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    if phone is None:
        return None
    digits = re.sub(r"\D", "", phone)
    if not digits:
        return None
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not PHONE_RE.match(digits):
        raise bad("Enter a valid Indian mobile number (+91 followed by 10 digits)")
    return f"+91{digits}"


async def email_taken(email: str, exclude_id: Optional[str] = None) -> bool:
    flt: dict = {"email": email}
    if exclude_id:
        flt["_id"] = {"$ne": to_oid(exclude_id)}
    return await db.users.count_documents(flt, limit=1) > 0


async def team_count(company_id: str, user_id: str) -> int:
    return await db.users.count_documents(
        {
            "company_id": company_id,
            "status": "active",
            "$or": [{"manager_id": user_id}, {"additional_supervisor_ids": user_id}],
        }
    )


async def active_super_admin_count(company_id: str) -> int:
    return await db.users.count_documents({"company_id": company_id, "role": SA, "status": "active"})


async def would_loop(company_id: str, user_id: str, new_manager_id: Optional[str]) -> bool:
    current, seen = new_manager_id, set()
    while current and current not in seen:
        if current == user_id:
            return True
        seen.add(current)
        doc = await db.users.find_one({"_id": to_oid(current), "company_id": company_id}, {"manager_id": 1})
        current = doc.get("manager_id") if doc else None
    return False


async def load_user_in_company(ctx: Ctx, user_id: str, label: str = "Person") -> User:
    doc = await db.users.find_one({"_id": to_oid(user_id), "company_id": ctx.company_id})
    if not doc:
        raise bad(f"{label} not found", 404)
    return User.from_mongo(doc)


async def validate_regions(ctx: Ctx, region_ids: list[str]) -> list[str]:
    region_ids = list(dict.fromkeys(region_ids or []))
    for rid in region_ids:
        if not await db.regions.count_documents({"_id": to_oid(rid), "company_id": ctx.company_id}, limit=1):
            raise bad("Region not found", 404)
    return region_ids


async def default_manager(ctx: Ctx, role: str) -> Optional[str]:
    """Sensible primary manager when none was chosen (never for field employees)."""
    if role == SA:
        return None
    if role in (SUP,) and ctx.role in (RM, ADMIN, SA):
        return ctx.user_id
    wanted = ALLOWED_MANAGER_ROLES[role]
    if ctx.role in wanted:
        return ctx.user_id
    doc = await db.users.find_one(
        {"company_id": ctx.company_id, "role": {"$in": wanted}, "status": "active"}, sort=[("created_at", 1)]
    )
    return str(doc["_id"]) if doc else None


async def validate_structure(
    ctx: Ctx,
    *,
    role: str,
    manager_id: Optional[str],
    region_ids: list[str],
    additional_ids: list[str],
    user_id: Optional[str] = None,
) -> dict:
    """Validate reporting line, regions and additional supervisors.

    Returns normalized {manager_id, region_ids, additional_supervisor_ids}.
    """
    if role == FE and not manager_id:
        raise bad("Choose a supervisor for this field employee")
    if role == SA:
        manager_id = None
    if user_id and manager_id == user_id:
        raise bad("This would create a reporting loop")
    manager = None
    if manager_id:
        manager = await load_user_in_company(ctx, manager_id, "Manager")
        if user_id and await would_loop(ctx.company_id, user_id, manager_id):
            raise bad("This would create a reporting loop")
        if manager.status != "active":
            raise bad("The chosen manager is deactivated")
        allowed = ALLOWED_MANAGER_ROLES[role]
        if manager.role not in allowed:
            names = " or ".join(ROLE_LABELS[r] for r in allowed)
            raise bad(f"A {ROLE_LABELS[role]} must report to a {names}")
        if ctx.role in (RM, SUP) and manager.id != ctx.user_id and not await can_see(ctx, manager.id):
            raise perms.forbid("This manager is outside your regions")

    region_ids = await validate_regions(ctx, region_ids)
    if role in (SA, ADMIN):
        region_ids = []
    if role in (SUP, FE) and len(region_ids) > 1:
        raise bad(f"A {ROLE_LABELS[role]} can belong to only one region")
    if role == FE and not region_ids and manager:
        region_ids = list(manager.region_ids[:1])
    if role == SUP and manager and manager.role == RM:
        if not region_ids or region_ids[0] not in manager.region_ids:
            raise bad("Pick a region that this Regional Manager covers")
    if ctx.role == RM and role in (SUP, FE) and region_ids and region_ids[0] not in ctx.user.region_ids:
        raise perms.forbid("This region is outside your regions")

    additional: list[str] = []
    if role == FE:
        for sid in dict.fromkeys(additional_ids or []):
            if sid == manager_id:
                continue
            sup = await load_user_in_company(ctx, sid, "Supervisor")
            if sup.role != SUP or sup.status != "active":
                raise bad("Additional supervisors must be active supervisors")
            if ctx.role in (RM, SUP) and sup.id != ctx.user_id and not await can_see(ctx, sup.id):
                raise perms.forbid("This supervisor is outside your regions")
            additional.append(sid)
    return {"manager_id": manager_id, "region_ids": region_ids, "additional_supervisor_ids": additional}


async def _lookup_names(company_id: str, ids: set[str], collection: str, fields: dict) -> dict[str, dict]:
    if not ids:
        return {}
    oids = [to_oid(i) for i in ids]
    cursor = db[collection].find({"_id": {"$in": oids}, "company_id": company_id}, fields)
    return {str(d["_id"]): d async for d in cursor}


def _person_summary(doc: Optional[dict]) -> Optional[dict]:
    if not doc:
        return None
    return {
        "id": str(doc["_id"]),
        "name": doc["name"],
        "role": doc["role"],
        "role_label": ROLE_LABELS[doc["role"]],
        "status": doc.get("status", "active"),
    }


async def serialize_users(company_id: str, users: list[User]) -> list[dict]:
    person_ids: set[str] = set()
    region_ids: set[str] = set()
    for u in users:
        if u.manager_id:
            person_ids.add(u.manager_id)
        person_ids.update(u.additional_supervisor_ids)
        region_ids.update(u.region_ids)
    people = await _lookup_names(company_id, person_ids, "users", {"name": 1, "role": 1, "status": 1})
    regions = await _lookup_names(company_id, region_ids, "regions", {"name": 1})
    out = []
    for u in users:
        out.append(
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "phone": u.phone,
                "employee_code": u.employee_code,
                "role": u.role,
                "role_label": ROLE_LABELS[u.role],
                "status": u.status,
                "is_demo": u.is_demo,
                "branch_id": u.branch_id,
                "department_id": u.department_id,
                "travel_mode": u.travel_mode or "two_wheeler",
                "theme": u.theme or "system",
                "region_ids": u.region_ids,
                "regions": [{"id": r, "name": regions[r]["name"]} for r in u.region_ids if r in regions],
                "manager_id": u.manager_id,
                "manager": _person_summary(people.get(u.manager_id)) if u.manager_id else None,
                "additional_supervisor_ids": u.additional_supervisor_ids,
                "additional_supervisors": [
                    _person_summary(people[s]) for s in u.additional_supervisor_ids if s in people
                ],
                "created_at": u.created_at.isoformat(),
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
        )
    return out


async def serialize_user(company_id: str, user: User) -> dict:
    return (await serialize_users(company_id, [user]))[0]


def snapshot(user: User) -> dict:
    """Audit-friendly view of editable fields."""
    return {
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "employee_code": user.employee_code,
        "role": user.role,
        "region_ids": user.region_ids,
        "manager_id": user.manager_id,
        "additional_supervisor_ids": user.additional_supervisor_ids,
        "branch_id": user.branch_id,
        "department_id": user.department_id,
        "travel_mode": user.travel_mode or "two_wheeler",
        "status": user.status,
    }


async def reporting_snapshot(company_id: str, user: User) -> dict:
    people = await _lookup_names(
        company_id, {user.manager_id, *user.additional_supervisor_ids} - {None}, "users", {"name": 1}
    )
    return {
        "primary_supervisor": {"id": user.manager_id, "name": people.get(user.manager_id, {}).get("name")}
        if user.manager_id
        else None,
        "additional_supervisors": [
            {"id": s, "name": people.get(s, {}).get("name")} for s in user.additional_supervisor_ids
        ],
    }


def actor_can(ctx: Ctx, target: User, perm_name: str) -> bool:
    """Action-level checks; assumes target is already visible to ctx."""
    if target.id == ctx.user_id:
        return perm_name == "edit" and ctx.role in (SA, ADMIN)
    if ctx.role == SA:
        return True
    if ctx.role == ADMIN:
        if target.role == SA:
            return perm_name in ("deactivate", "change_role")  # backend returns the Super Admin guard message
        return True
    if ctx.role == RM:
        if perm_name == "change_role":
            return False
        if perm_name == "reassign":
            return target.role == FE
        return target.role in (SUP, FE)
    if ctx.role == SUP:
        return perm_name == "edit" and perms.is_enabled(ctx.company, perms.SUP_EDIT_TEAM)
    return False


def can_flags(ctx: Ctx, target: User) -> dict:
    return {
        "edit": actor_can(ctx, target, "edit"),
        "change_role": actor_can(ctx, target, "change_role"),
        "reassign": target.role == FE and actor_can(ctx, target, "reassign"),
        "deactivate": target.status == "active" and actor_can(ctx, target, "deactivate"),
        "reactivate": target.status != "active" and actor_can(ctx, target, "deactivate"),
        "reset_password": actor_can(ctx, target, "reset_password"),
    }
