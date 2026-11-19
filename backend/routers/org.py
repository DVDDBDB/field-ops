from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, get_scoped, require_roles, scoped, to_oid
from core.models import ADMIN, FE, RM, ROLE_LABELS, ROLE_RANK, SA, SUP, Region, User
from services import audit
from services.people import bad
from services.visibility import scope_filter

router = APIRouter(tags=["organization"])


class RegionIn(BaseModel):
    name: str
    description: str = ""


class RegionUpdateIn(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


async def region_stats(ctx: Ctx, regions: list[dict]) -> list[dict]:
    out = []
    for r in regions:
        rid = str(r["_id"])
        sups = await db.users.count_documents(scoped(ctx, {"role": SUP, "status": "active", "region_ids": rid}))
        emps = await db.users.count_documents(scoped(ctx, {"role": FE, "status": "active", "region_ids": rid}))
        rms = await db.users.find(scoped(ctx, {"role": RM, "status": "active", "region_ids": rid}), {"name": 1}).to_list(20)
        out.append({
            "id": rid,
            "name": r["name"],
            "description": r.get("description", ""),
            "supervisor_count": sups,
            "employee_count": emps,
            "regional_managers": [{"id": str(m["_id"]), "name": m["name"]} for m in rms],
        })
    return out


async def regions_for(ctx: Ctx) -> list[dict]:
    flt = scoped(ctx)
    if ctx.role in (RM, SUP, FE):
        flt["_id"] = {"$in": [to_oid(r) for r in ctx.user.region_ids]}
    docs = await db.regions.find(flt).sort("name", 1).to_list(200)
    return await region_stats(ctx, docs)


@router.get("/regions")
async def list_regions(ctx: Ctx = Depends(get_ctx)):
    return {"items": await regions_for(ctx)}


@router.post("/regions", status_code=201)
async def create_region(body: RegionIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    name = body.name.strip()
    if not name:
        raise bad("Enter a region name")
    if await db.regions.count_documents(scoped(ctx, {"name": name}), limit=1):
        raise bad("A region with this name already exists", 409)
    region = Region(company_id=ctx.company_id, name=name, description=body.description.strip())
    res = await db.regions.insert_one(region.to_mongo())
    await audit.record(ctx.company_id, audit.REGION_CREATED, actor=ctx.actor(),
                       target={"type": "region", "id": str(res.inserted_id), "name": name},
                       after={"name": name, "description": region.description})
    return (await region_stats(ctx, [await db.regions.find_one({"_id": res.inserted_id})]))[0]


@router.patch("/regions/{region_id}")
async def update_region(region_id: str, body: RegionUpdateIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    doc = await get_scoped(ctx, "regions", region_id, "Region not found")
    update = {}
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise bad("Enter a region name")
        if name != doc["name"] and await db.regions.count_documents(scoped(ctx, {"name": name}), limit=1):
            raise bad("A region with this name already exists", 409)
        update["name"] = name
    if body.description is not None:
        update["description"] = body.description.strip()
    if update:
        await db.regions.update_one({"_id": doc["_id"]}, {"$set": update})
        await audit.record(ctx.company_id, audit.REGION_UPDATED, actor=ctx.actor(),
                           target={"type": "region", "id": region_id, "name": update.get("name", doc["name"])},
                           before={k: doc.get(k) for k in update}, after=update)
    return (await region_stats(ctx, [await db.regions.find_one({"_id": doc["_id"]})]))[0]


def _node(u: User, region_names: dict, relation: str = "primary") -> dict:
    return {
        "id": u.id,
        "name": u.name,
        "role": u.role,
        "role_label": ROLE_LABELS[u.role],
        "employee_code": u.employee_code,
        "regions": [region_names[r] for r in u.region_ids if r in region_names],
        "is_demo": u.is_demo,
        "relation": relation,
        "children": [],
        "team_count": 0,
    }


@router.get("/org/tree")
async def org_tree(ctx: Ctx = Depends(get_ctx)):
    """Expandable hierarchy within the caller's scope. Field employees: 403."""
    if ctx.role == FE:
        raise bad("You don't have access to the organization chart", 403)
    flt = await scope_filter(ctx)
    docs = await db.users.find({"$and": [flt, {"status": "active"}]}).to_list(5000)
    users = {d["_id"].__str__(): User.from_mongo(d) for d in docs}
    users[ctx.user_id] = ctx.user
    region_names = {str(r["_id"]): r["name"] async for r in db.regions.find(scoped(ctx), {"name": 1})}

    children: dict[str, list[tuple[User, str]]] = {uid: [] for uid in users}
    roots: list[User] = []
    if ctx.role in (SA, ADMIN):
        for u in users.values():
            if u.manager_id and u.manager_id in users:
                children[u.manager_id].append((u, "primary"))
            else:
                roots.append(u)
            for s in u.additional_supervisor_ids:
                if s in users:
                    children[s].append((u, "additional"))
    else:
        roots = [ctx.user]
        for u in users.values():
            if u.id == ctx.user_id:
                continue
            if u.role == SUP and ctx.role == RM:
                children[ctx.user_id].append((u, "primary"))
            elif u.role == FE:
                if u.manager_id in users:
                    children[u.manager_id].append((u, "primary"))
                for s in u.additional_supervisor_ids:
                    if s in users:
                        children[s].append((u, "additional"))

    def build(u: User, relation: str, seen: frozenset) -> dict:
        node = _node(u, region_names, relation)
        if u.id in seen:
            return node
        kids = sorted(children.get(u.id, []), key=lambda t: (-ROLE_RANK[t[0].role], t[1] != "primary", t[0].name))
        node["children"] = [build(k, rel, seen | {u.id}) if rel == "primary" else _node(k, region_names, rel)
                            for k, rel in kids]
        node["team_count"] = len(node["children"])
        return node

    roots.sort(key=lambda u: (-ROLE_RANK[u.role], u.name))
    return {"roots": [build(r, "primary", frozenset()) for r in roots], "total": len(users)}
