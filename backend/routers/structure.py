"""Branches & Departments (Phase 6, REQ-251/252)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, require_roles, to_oid
from core.models import ADMIN, FE, SA, utcnow
from services import audit
from services.people import bad

router = APIRouter(tags=["structure"])
KINDS = {"branches": "branch", "departments": "department"}


class BranchIn(BaseModel):
    name: str
    city: str = ""
    address: str = ""
    geofence_id: Optional[str] = None


class DepartmentIn(BaseModel):
    name: str


def out(d: dict, counts: dict) -> dict:
    o = {"id": str(d["_id"]), "name": d["name"], "is_demo": d.get("is_demo", False), "people": counts.get(str(d["_id"]), 0)}
    for k in ("city", "address", "geofence_id"):
        if k in d:
            o[k] = d[k]
    return o


async def _counts(ctx: Ctx, field: str) -> dict:
    rows = await db.users.aggregate([{"$match": {"company_id": ctx.company_id, field: {"$ne": None}}},
                                     {"$group": {"_id": f"${field}", "n": {"$sum": 1}}}]).to_list(1000)
    return {r["_id"]: r["n"] for r in rows}


def _coll(kind: str):
    if kind not in KINDS:
        raise HTTPException(status_code=404, detail="Not found")
    return db[kind]


@router.get("/org/{kind}")
async def list_items(kind: str, ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Only managers can see company structure")
    coll = _coll(kind)
    docs = await coll.find({"company_id": ctx.company_id}).sort("name", 1).to_list(1000)
    counts = await _counts(ctx, f"{KINDS[kind]}_id")
    return {"items": [out(d, counts) for d in docs]}


async def _validate(ctx: Ctx, kind: str, body: dict, current_id: Optional[str] = None) -> dict:
    name = (body.get("name") or "").strip()
    if not name:
        raise bad("Enter a name")
    dup = await _coll(kind).find_one({"company_id": ctx.company_id, "name_lc": name.lower(), **({"_id": {"$ne": to_oid(current_id)}} if current_id else {})})
    if dup:
        raise bad(f"A {KINDS[kind]} with this name already exists", 409)
    if kind == "branches" and body.get("geofence_id"):
        if not await db.geofences.find_one({"_id": to_oid(body["geofence_id"]), "company_id": ctx.company_id}):
            raise bad("Choose an office location from this company")
    return {**body, "name": name, "name_lc": name.lower()}


@router.post("/org/{kind}", status_code=201)
async def create_item(kind: str, body: dict, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    model = BranchIn if kind == "branches" else DepartmentIn
    _coll(kind)
    data = await _validate(ctx, kind, model(**body).model_dump())
    doc = {**data, "company_id": ctx.company_id, "is_demo": False, "created_at": utcnow(), "updated_at": utcnow()}
    res = await _coll(kind).insert_one(doc)
    doc["_id"] = res.inserted_id
    await audit.record(ctx.company_id, audit.STRUCTURE_UPDATED, actor=ctx.actor(), target={"type": KINDS[kind], "id": str(res.inserted_id), "name": data["name"]},
                       after={k: v for k, v in data.items() if k != "name_lc"})
    return out(doc, {})


@router.patch("/org/{kind}/{item_id}")
async def update_item(kind: str, item_id: str, body: dict, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    coll = _coll(kind)
    cur = await coll.find_one({"_id": to_oid(item_id), "company_id": ctx.company_id})
    if not cur:
        raise HTTPException(status_code=404, detail=f"{KINDS[kind].capitalize()} not found")
    model = BranchIn if kind == "branches" else DepartmentIn
    data = await _validate(ctx, kind, model(**{**{k: cur.get(k) for k in model.model_fields if cur.get(k) is not None}, **body}).model_dump(), item_id)
    await coll.update_one({"_id": cur["_id"]}, {"$set": {**data, "updated_at": utcnow()}})
    await audit.record(ctx.company_id, audit.STRUCTURE_UPDATED, actor=ctx.actor(), target={"type": KINDS[kind], "id": item_id, "name": data["name"]},
                       before={k: cur.get(k) for k in data if k != "name_lc"}, after={k: v for k, v in data.items() if k != "name_lc"})
    return out(await coll.find_one({"_id": cur["_id"]}), await _counts(ctx, f"{KINDS[kind]}_id"))


@router.delete("/org/{kind}/{item_id}")
async def delete_item(kind: str, item_id: str, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    coll = _coll(kind)
    cur = await coll.find_one({"_id": to_oid(item_id), "company_id": ctx.company_id})
    if not cur:
        raise HTTPException(status_code=404, detail=f"{KINDS[kind].capitalize()} not found")
    n = await db.users.count_documents({"company_id": ctx.company_id, f"{KINDS[kind]}_id": item_id})
    if n:
        raise bad(f"Move the {n} people in this {KINDS[kind]} first", 409)
    await coll.delete_one({"_id": cur["_id"]})
    await audit.record(ctx.company_id, audit.STRUCTURE_UPDATED, actor=ctx.actor(), target={"type": KINDS[kind], "id": item_id, "name": cur["name"]},
                       before={"name": cur["name"]}, after={"deleted": True})
    return {"ok": True}
