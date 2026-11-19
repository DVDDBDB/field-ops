"""Configurable role permissions + derived UI capabilities.

Values live on the company document (`company.permissions`) and are read on
every request, so a toggle applies to the role's very next API call.
"""
from fastapi import HTTPException

from core.models import ADMIN, FE, RM, ROLE_LABELS, SA, SUP

SUP_EDIT_TEAM = "supervisors_edit_team_profiles"
SUP_ADD_FE = "supervisors_add_field_employees"
RM_ADD_USERS = "regional_managers_add_users"
ADMIN_MANAGE_PERMS = "admins_manage_permissions"

DEFINITIONS = [
    {
        "key": SUP_EDIT_TEAM,
        "label": "Supervisors can edit team member profiles",
        "description": "Change name, phone and employee code of people in their team.",
        "role": SUP,
        "default": False,
    },
    {
        "key": SUP_ADD_FE,
        "label": "Supervisors can add field employees",
        "description": "Add new field employees directly into their own team.",
        "role": SUP,
        "default": False,
    },
    {
        "key": RM_ADD_USERS,
        "label": "Regional Managers can add users",
        "description": "Add supervisors and field employees inside their regions.",
        "role": RM,
        "default": True,
    },
    {
        "key": ADMIN_MANAGE_PERMS,
        "label": "Admins can manage permissions",
        "description": "Let Admins open this screen and change role permissions.",
        "role": ADMIN,
        "default": False,
    },
]
DEFINITIONS_BY_KEY = {d["key"]: d for d in DEFINITIONS}


def defaults() -> dict[str, bool]:
    return {d["key"]: d["default"] for d in DEFINITIONS}


def is_enabled(company, key: str) -> bool:
    return bool(company.permissions.get(key, DEFINITIONS_BY_KEY[key]["default"]))


def can_manage_permissions(ctx) -> bool:
    return ctx.role == SA or (ctx.role == ADMIN and is_enabled(ctx.company, ADMIN_MANAGE_PERMS))


def creatable_roles(ctx) -> list[str]:
    if ctx.role == SA:
        return [SA, ADMIN, RM, SUP, FE]
    if ctx.role == ADMIN:
        return [ADMIN, RM, SUP, FE]
    if ctx.role == RM and is_enabled(ctx.company, RM_ADD_USERS):
        return [SUP, FE]
    if ctx.role == SUP and is_enabled(ctx.company, SUP_ADD_FE):
        return [FE]
    return []


def capabilities(ctx) -> dict:
    role = ctx.role
    return {
        "view_people": role != FE,
        "view_org": role != FE,
        "add_user": bool(creatable_roles(ctx)),
        "creatable_roles": creatable_roles(ctx),
        "edit_team_profiles": role in (SA, ADMIN, RM) or (role == SUP and is_enabled(ctx.company, SUP_EDIT_TEAM)),
        "reassign": role in (SA, ADMIN, RM),
        "manage_permissions": can_manage_permissions(ctx),
        "view_audit": role in (SA, ADMIN),
        "edit_company": role == SA,
        "manage_regions": role in (SA, ADMIN),
    }


def list_for(company) -> list[dict]:
    return [
        {**d, "role_label": ROLE_LABELS[d["role"]], "enabled": is_enabled(company, d["key"])} for d in DEFINITIONS
    ]


def forbid(detail: str = "You don't have permission to do this") -> HTTPException:
    return HTTPException(status_code=403, detail=detail)
