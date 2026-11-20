"""Customer/site CRM, categories, Places proxy and file storage endpoints."""
import os
import re
import uuid
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, ctx_from_token, get_ctx, require_roles, to_oid
from core.models import ADMIN, FE, RM, SA, SUP, utcnow
from services import audit, crm, geo, storage
from services import tracking as tr
from services.people import bad
from services.visibility import ensure_visible, scope_filter

router = APIRouter(tags=["customers"])


class SiteIn(BaseModel):
    name: str = ""
    address: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None
    radius_m: Optional[int] = None


class ContactIn(BaseModel):
    name: str
    designation: str = ""
    phone: str = ""
    email: str = ""


class CustomerIn(BaseModel):
    name: str
    category: str
    status: str = "lead"
    tags: list[str] = []
    notes: str = ""
    assigned_employee_id: Optional[str] = None
    assigned_supervisor_id: Optional[str] = None
    sites: list[SiteIn] = []
    contacts: list[ContactIn] = []


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    status: Optional[str] = None
    tags: Optional[list[str]] = None
    notes: Optional[str] = None
    assigned_employee_id: Optional[str] = None
    assigned_supervisor_id: Optional[str] = None


def clean_site(ctx: Ctx, s: SiteIn, sid: Optional[str] = None) -> dict:
    if s.lat is None or s.lng is None:
        raise bad("Add a map location for this site")
    if not (-90 <= s.lat <= 90 and -180 <= s.lng <= 180):
        raise bad("Enter a valid latitude and longitude")
    radius = s.radius_m or tr.settings_for(ctx.company)["geofence_radius_m"]
    if not 20 <= radius <= 5000:
        raise bad("Site radius must be between 20 and 5000 m")
    return {"id": sid or uuid.uuid4().hex[:12], "name": s.name.strip() or "Main site", "address": s.address.strip(),
            "lat": s.lat, "lng": s.lng, "radius_m": radius}


def clean_contact(c: ContactIn, cid: Optional[str] = None) -> dict:
    if not c.name.strip():
        raise bad("Enter the contact's name")
    phone = re.sub(r"[\s-]", "", c.phone or "")
    if phone:
        if re.fullmatch(r"[6-9]\d{9}", phone):
            phone = "+91" + phone
        if not crm.PHONE_RE.match(phone):
            raise bad("Enter a valid +91 phone number")
    email = (c.email or "").strip().lower()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise bad("Enter a valid email address")
    return {"id": cid or uuid.uuid4().hex[:12], "name": c.name.strip(), "designation": c.designation.strip(),
            "phone": phone, "email": email}


def clean_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in tags:
        t = t.strip().lower()
        if t and t not in out:
            out.append(t[:30])
    return out[:20]


def check_fields(ctx: Ctx, name: Optional[str], category: Optional[str], status: Optional[str]) -> None:
    if name is not None and not name.strip():
        raise bad("Enter the customer name")
    if category is not None and category not in crm.categories_for(ctx.company):
        raise bad("Choose a category")
    if status is not None and status not in crm.STATUSES:
        raise bad("Choose a status")


async def resolve_assignment(ctx: Ctx, emp_id: Optional[str], sup_id: Optional[str]) -> tuple[str, Optional[str], Optional[str]]:
    """Returns (employee_id, supervisor_id, region_id)."""
    if ctx.role == FE:
        return ctx.user_id, ctx.user.manager_id, (ctx.user.region_ids or [None])[0]
    if not emp_id:
        raise bad("Choose an assigned employee")
    emp = await ensure_visible(ctx, emp_id)
    if sup_id:
        sup = await ensure_visible(ctx, sup_id)
        if sup.role == FE:
            raise bad("Choose a supervisor or manager")
    else:
        sup_id = emp.manager_id if emp.role == FE else emp.id
    return emp.id, sup_id, (emp.region_ids or [None])[0]


def can_reassign(ctx: Ctx) -> bool:
    return ctx.role in (SA, ADMIN, RM, SUP)


async def customer_detail(ctx: Ctx, c: dict) -> dict:
    tz = ctx.company.timezone
    names = await crm.user_names([c.get("assigned_employee_id"), c.get("assigned_supervisor_id")])
    out = crm.customer_summary(c, names, await crm.region_names(ctx.company_id))
    cid = str(c["_id"])
    mflt = {**await crm.meeting_filter(ctx), "customer_id": cid}
    now = utcnow()
    upcoming = await db.meetings.find({**mflt, "status": {"$in": ["planned", "in_progress"]},
                                       "end_at": {"$gte": now - geo_timedelta()}}).sort("start_at", 1).to_list(20)
    visits = await db.meetings.find({**mflt, "status": {"$in": ["completed", "report_pending", "in_progress", "missed", "cancelled"]}}
                                    ).sort("start_at", -1).to_list(100)
    fus = await db.follow_ups.find({"company_id": ctx.company_id, "customer_id": cid,
                                    "status": {"$in": ["open", "in_progress"]}}).sort("due_at", 1).to_list(50)
    return {
        **out, "notes": c.get("notes", ""), "sites": [crm.site_out(s) for s in c.get("sites", [])],
        "contacts": [crm.contact_out(x) for x in c.get("contacts", [])],
        "upcoming_meetings": [crm.meeting_out(m, tz) for m in upcoming],
        "visits": [crm.meeting_out(m, tz) for m in visits],
        "follow_ups": [crm.follow_up_out(f, tz, now) for f in fus],
        "documents": await crm.files_for("customer", cid, tz),
        "created_at": crm.iso(c.get("created_at")),
        "can": {"edit": True, "reassign": can_reassign(ctx), "schedule": True},
    }


def geo_timedelta():
    from datetime import timedelta
    return timedelta(hours=12)


# ---------------- Meta + categories ----------------
@router.get("/customers/meta")
async def customers_meta(ctx: Ctx = Depends(get_ctx)):
    flt = await crm.customer_filter(ctx)
    tags = sorted(await db.customers.distinct("tags", flt))
    users = [] if ctx.role == FE else await db.users.find(
        {"$and": [await scope_filter(ctx), {"status": "active"}]}, {"name": 1, "role": 1, "manager_id": 1}).sort("name", 1).to_list(5000)
    if ctx.role != FE and not any(str(u["_id"]) == ctx.user_id for u in users):
        users.append({"_id": ctx.user.id, "name": ctx.user.name, "role": ctx.role})
    regions = await crm.region_names(ctx.company_id)
    if ctx.role not in (SA, ADMIN):
        regions = {k: v for k, v in regions.items() if k in ctx.user.region_ids}
    return {
        "categories": crm.categories_for(ctx.company),
        "statuses": [{"key": k, "label": v} for k, v in crm.STATUSES.items()],
        "tags": tags,
        "employees": [{"id": str(u["_id"]), "name": u["name"], "role": u["role"]} for u in users if u["role"] == FE],
        "supervisors": [{"id": str(u["_id"]), "name": u["name"], "role": u["role"]} for u in users if u["role"] in (SUP, RM, ADMIN, SA)],
        "regions": [{"id": k, "name": v} for k, v in sorted(regions.items(), key=lambda x: x[1])],
        "can_manage_categories": ctx.role in (SA, ADMIN),
        "default_radius_m": tr.settings_for(ctx.company)["geofence_radius_m"],
    }


class CategoryIn(BaseModel):
    name: str


@router.get("/customer-categories")
async def list_categories(ctx: Ctx = Depends(get_ctx)):
    return {"items": crm.categories_for(ctx.company), "defaults": crm.DEFAULT_CATEGORIES}


@router.post("/customer-categories", status_code=201)
async def add_category(body: CategoryIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    name = body.name.strip()
    cats = crm.categories_for(ctx.company)
    if not name:
        raise bad("Enter a category name")
    if name.lower() in (c.lower() for c in cats):
        raise bad("This category already exists", 409)
    new = cats + [name]
    await db.companies.update_one({"_id": to_oid(ctx.company_id)}, {"$set": {"crm_categories": new}})
    await audit.record(ctx.company_id, audit.CATEGORY_CREATED, actor=ctx.actor(), target={"type": "category", "id": name, "name": name})
    return {"items": new}


@router.delete("/customer-categories/{name}")
async def delete_category(name: str, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    cats = crm.categories_for(ctx.company)
    if name not in cats:
        raise HTTPException(status_code=404, detail="Category not found")
    if len(cats) == 1:
        raise bad("Keep at least one category")
    if await db.customers.count_documents({"company_id": ctx.company_id, "category": name, "deleted": {"$ne": True}}, limit=1):
        raise bad("This category is used by customers")
    new = [c for c in cats if c != name]
    await db.companies.update_one({"_id": to_oid(ctx.company_id)}, {"$set": {"crm_categories": new}})
    await audit.record(ctx.company_id, audit.CATEGORY_DELETED, actor=ctx.actor(), target={"type": "category", "id": name, "name": name})
    return {"items": new}


# ---------------- Customers ----------------
@router.get("/customers")
async def list_customers(q: Optional[str] = None, status: Optional[str] = None, category: Optional[str] = None,
                         tag: Optional[str] = None, employee: Optional[str] = None, region: Optional[str] = None,
                         limit: int = Query(300, le=1000), ctx: Ctx = Depends(get_ctx)):
    conds: list[dict] = [await crm.customer_filter(ctx)]
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        conds.append({"$or": [{"name": rx}, {"tags": rx}, {"sites.address": rx}, {"contacts.name": rx}]})
    for field, val in (("status", status), ("category", category), ("tags", tag),
                       ("assigned_employee_id", employee), ("region_id", region)):
        if val:
            conds.append({field: val})
    flt = {"$and": conds}
    total = await db.customers.count_documents(flt)
    docs = await db.customers.find(flt).sort("name_lower", 1).limit(limit).to_list(limit)
    names = await crm.user_names([d.get("assigned_employee_id") for d in docs] + [d.get("assigned_supervisor_id") for d in docs])
    regions = await crm.region_names(ctx.company_id)
    return {"count": total, "items": [crm.customer_summary(d, names, regions) for d in docs]}


@router.post("/customers", status_code=201)
async def create_customer(body: CustomerIn, ctx: Ctx = Depends(get_ctx)):
    check_fields(ctx, body.name, body.category, body.status)
    emp_id, sup_id, region_id = await resolve_assignment(ctx, body.assigned_employee_id, body.assigned_supervisor_id)
    sites = [clean_site(ctx, s) for s in body.sites]
    contacts = [clean_contact(c) for c in body.contacts]
    now = utcnow()
    doc = {
        "company_id": ctx.company_id, "name": body.name.strip(), "name_lower": body.name.strip().lower(),
        "category": body.category, "status": "lead" if ctx.role == FE else body.status,
        "tags": clean_tags(body.tags), "notes": body.notes.strip(), "assigned_employee_id": emp_id,
        "assigned_supervisor_id": sup_id, "region_id": region_id, "sites": sites, "contacts": contacts,
        "is_demo": False, "created_by": ctx.user_id, "created_at": now, "updated_at": now,
    }
    res = await db.customers.insert_one(doc)
    doc["_id"] = res.inserted_id
    await audit.record(ctx.company_id, audit.CUSTOMER_CREATED, actor=ctx.actor(),
                       target={"type": "customer", "id": str(res.inserted_id), "name": doc["name"]})
    return await customer_detail(ctx, doc)


@router.get("/customers/{cid}")
async def get_customer(cid: str, ctx: Ctx = Depends(get_ctx)):
    await crm.mark_missed(ctx.company)
    return await customer_detail(ctx, await crm.ensure_customer(ctx, cid))


@router.patch("/customers/{cid}")
async def update_customer(cid: str, body: CustomerUpdate, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, cid)
    check_fields(ctx, body.name, body.category, body.status)
    upd = body.model_dump(exclude_none=True, exclude={"assigned_employee_id", "assigned_supervisor_id"})
    if "name" in upd:
        upd["name"] = upd["name"].strip()
        upd["name_lower"] = upd["name"].lower()
    if "tags" in upd:
        upd["tags"] = clean_tags(upd["tags"])
    if body.assigned_employee_id or body.assigned_supervisor_id:
        if not can_reassign(ctx):
            raise HTTPException(status_code=403, detail="Only managers can change the assignment")
        emp_id, sup_id, region_id = await resolve_assignment(
            ctx, body.assigned_employee_id or c["assigned_employee_id"], body.assigned_supervisor_id)
        upd.update({"assigned_employee_id": emp_id, "assigned_supervisor_id": sup_id, "region_id": region_id})
    changed = {k: v for k, v in upd.items() if c.get(k) != v and k != "name_lower"}
    if changed:
        await db.customers.update_one({"_id": c["_id"]}, {"$set": {**upd, "updated_at": utcnow()}})
        await audit.record(ctx.company_id, audit.CUSTOMER_UPDATED, actor=ctx.actor(),
                           target={"type": "customer", "id": cid, "name": c["name"]},
                           before={k: c.get(k) for k in changed}, after=changed)
    return await customer_detail(ctx, await db.customers.find_one({"_id": c["_id"]}))


@router.post("/customers/{cid}/sites", status_code=201)
async def add_site(cid: str, body: SiteIn, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, cid)
    site = clean_site(ctx, body)
    await db.customers.update_one({"_id": c["_id"]}, {"$push": {"sites": site}, "$set": {"updated_at": utcnow()}})
    return await customer_detail(ctx, await db.customers.find_one({"_id": c["_id"]}))


@router.patch("/customers/{cid}/sites/{sid}")
async def update_site(cid: str, sid: str, body: SiteIn, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, cid)
    if not any(s["id"] == sid for s in c.get("sites", [])):
        raise HTTPException(status_code=404, detail="Site not found")
    site = clean_site(ctx, body, sid)
    await db.customers.update_one({"_id": c["_id"], "sites.id": sid}, {"$set": {"sites.$": site, "updated_at": utcnow()}})
    return await customer_detail(ctx, await db.customers.find_one({"_id": c["_id"]}))


@router.delete("/customers/{cid}/sites/{sid}")
async def delete_site(cid: str, sid: str, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, cid)
    if await db.meetings.count_documents({"company_id": ctx.company_id, "customer_id": cid, "site_id": sid, "status": {"$in": ["planned", "in_progress"]}}, limit=1):
        raise bad("This site has upcoming meetings")
    await db.customers.update_one({"_id": c["_id"]}, {"$pull": {"sites": {"id": sid}}})
    return await customer_detail(ctx, await db.customers.find_one({"_id": c["_id"]}))


@router.post("/customers/{cid}/contacts", status_code=201)
async def add_contact(cid: str, body: ContactIn, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, cid)
    await db.customers.update_one({"_id": c["_id"]}, {"$push": {"contacts": clean_contact(body)}, "$set": {"updated_at": utcnow()}})
    return await customer_detail(ctx, await db.customers.find_one({"_id": c["_id"]}))


@router.patch("/customers/{cid}/contacts/{contact_id}")
async def update_contact(cid: str, contact_id: str, body: ContactIn, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, cid)
    if not any(x["id"] == contact_id for x in c.get("contacts", [])):
        raise HTTPException(status_code=404, detail="Contact not found")
    await db.customers.update_one({"_id": c["_id"], "contacts.id": contact_id},
                                  {"$set": {"contacts.$": clean_contact(body, contact_id), "updated_at": utcnow()}})
    return await customer_detail(ctx, await db.customers.find_one({"_id": c["_id"]}))


@router.delete("/customers/{cid}/contacts/{contact_id}")
async def delete_contact(cid: str, contact_id: str, ctx: Ctx = Depends(get_ctx)):
    c = await crm.ensure_customer(ctx, cid)
    await db.customers.update_one({"_id": c["_id"]}, {"$pull": {"contacts": {"id": contact_id}}})
    return await customer_detail(ctx, await db.customers.find_one({"_id": c["_id"]}))


# ---------------- Places (backend proxy) ----------------
@router.get("/places/suggest")
async def places_suggest(q: str = Query(..., min_length=3), ctx: Ctx = Depends(get_ctx)):
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        raise HTTPException(status_code=503, detail="Address suggestions unavailable: Google Maps key not configured")
    try:
        async with httpx.AsyncClient(timeout=8) as c:
            r = await c.post("https://places.googleapis.com/v1/places:searchText",
                             headers={"X-Goog-Api-Key": key,
                                      "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.location"},
                             json={"textQuery": q, "regionCode": "IN", "pageSize": 6})
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Address search failed. Try again.")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Address search failed: check the Google Maps key (Places API)")
    return {"items": [{"name": p.get("displayName", {}).get("text"), "address": p.get("formattedAddress"),
                       "lat": p["location"]["latitude"], "lng": p["location"]["longitude"]}
                      for p in r.json().get("places", []) if p.get("location")]}


# ---------------- Files (Emergent Object Storage) ----------------
async def ensure_file_owner(ctx: Ctx, owner_type: str, owner_id: str, writing: bool) -> dict:
    if owner_type == "customer":
        return await crm.ensure_customer(ctx, owner_id)
    if owner_type == "meeting":
        m = await crm.ensure_meeting(ctx, owner_id)
        if writing:
            if ctx.role == FE and m["employee_id"] != ctx.user_id:
                raise HTTPException(status_code=403, detail="Only the assigned employee can do this")
            if ctx.role == FE and m.get("report"):
                raise HTTPException(status_code=409, detail="This report has been submitted and is read-only")
        return m
    if owner_type == "receipt":  # Phase 8 expense receipts + signatures: owned by the uploading employee
        if writing and owner_id != ctx.user_id:
            raise HTTPException(status_code=403, detail="Upload receipts for your own expenses")
        from services.visibility import ensure_visible
        await ensure_visible(ctx, owner_id)
        return {}
    raise bad("Unknown file owner")


@router.post("/files", status_code=201)
async def upload_file(
    file: UploadFile = File(...), kind: str = Form(...), owner_type: str = Form(...), owner_id: str = Form(...),
    client_id: Optional[str] = Form(None), duration_s: Optional[float] = Form(None), queued: Optional[str] = Form(None),
    ctx: Ctx = Depends(get_ctx),
):
    if kind not in crm.FILE_LIMITS:
        raise bad("Unknown file type")
    if client_id:
        existing = await db.files.find_one({"company_id": ctx.company_id, "uploader.id": ctx.user_id, "client_id": client_id})
        if existing:
            return crm.file_out(existing, ctx.company.timezone)
    await ensure_file_owner(ctx, owner_type, owner_id, writing=True)
    ctype = file.content_type or "application/octet-stream"
    if kind == "photo" and not ctype.startswith("image/"):
        raise bad("Choose a photo (JPG, PNG or HEIC)")
    if kind == "voice":
        if duration_s is None:
            raise bad("Add the recording length")
        if duration_s > crm.VOICE_MAX_S:
            raise bad("Recording limit is 10 minutes")
    data = await file.read(crm.FILE_LIMITS[kind] + 1)
    if len(data) > crm.FILE_LIMITS[kind]:
        raise HTTPException(status_code=413, detail="File too large")
    if not data:
        raise bad("The file is empty")
    name = (file.filename or f"{kind}").split("/")[-1][:120]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "bin"
    path = f"{storage.APP_NAME}/{ctx.company_id}/{owner_type}/{uuid.uuid4().hex}.{ext}"
    try:
        result = await storage.put_object(path, data, ctype)
    except Exception:
        raise HTTPException(status_code=502, detail="Upload failed. Try again.")
    doc = {"company_id": ctx.company_id, "owner_type": owner_type, "owner_id": owner_id, "kind": kind,
           "storage_path": result["path"], "name": name, "content_type": ctype, "size": len(data),
           "duration_s": duration_s, "client_id": client_id, "synced_later": queued == "true",
           "uploader": {"id": ctx.user_id, "name": ctx.user.name}, "is_deleted": False, "created_at": utcnow()}
    try:
        res = await db.files.insert_one(doc)
    except Exception:  # concurrent duplicate client_id
        existing = await db.files.find_one({"company_id": ctx.company_id, "uploader.id": ctx.user_id, "client_id": client_id})
        return crm.file_out(existing, ctx.company.timezone)
    doc["_id"] = res.inserted_id
    if owner_type == "customer":
        await audit.record(ctx.company_id, audit.DOCUMENT_UPLOADED, actor=ctx.actor(),
                           target={"type": "customer", "id": owner_id}, meta={"file": name, "size": len(data)})
    return crm.file_out(doc, ctx.company.timezone)


@router.get("/files/{fid}/content")
async def file_content(fid: str, request: Request, exp: Optional[int] = None, sig: Optional[str] = None):
    f = await db.files.find_one({"_id": to_oid(fid), "is_deleted": False})
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    if exp is not None and sig:
        if not storage.verify_link(fid, exp, sig):
            raise HTTPException(status_code=403, detail="This link has expired")
    else:
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Not authenticated")
        ctx = await ctx_from_token(header[7:])
        if ctx.company_id != f["company_id"]:
            raise HTTPException(status_code=404, detail="File not found")
        await ensure_file_owner(ctx, f["owner_type"], f["owner_id"], writing=False)
    try:
        data, _ = await storage.get_object(f["storage_path"])
    except Exception:
        raise HTTPException(status_code=502, detail="Couldn't load this file. Try again.")
    safe = re.sub(r'[^A-Za-z0-9._ -]', "_", f["name"])
    return Response(content=data, media_type=f["content_type"],
                    headers={"Content-Disposition": f'inline; filename="{safe}"', "Cache-Control": "private, max-age=600"})


@router.delete("/files/{fid}")
async def delete_file(fid: str, ctx: Ctx = Depends(get_ctx)):
    f = await db.files.find_one({"_id": to_oid(fid), "company_id": ctx.company_id, "is_deleted": False})
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    await ensure_file_owner(ctx, f["owner_type"], f["owner_id"], writing=True)
    if ctx.role == FE and f["uploader"]["id"] != ctx.user_id:
        raise HTTPException(status_code=403, detail="You can only remove your own files")
    await db.files.update_one({"_id": f["_id"]}, {"$set": {"is_deleted": True, "deleted_at": utcnow()}})
    return {"ok": True}
