"""Excel import (Phase 6, REQ-260..264): template → tokenised preview with row errors → confirm.
Nothing is saved until confirm. Rows are created through the same endpoints the apps use, so every rule applies."""
import io
import re
import secrets
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from core.db import db
from core.deps import Ctx, get_ctx
from core.models import FE, ROLE_LABELS, utcnow
from services import audit, crm
from services.people import bad

router = APIRouter(tags=["imports"])
MAX_ROWS = 2000
TTL = timedelta(hours=2)
COLUMNS = {
    "meetings": [("customer", True), ("site", False), ("date", True), ("start_time", True), ("duration_min", False), ("priority", False),
                 ("timing", False), ("employee_email", False), ("purpose", False)],
    "customers": [("name", True), ("category", True), ("status", False), ("site_name", False), ("site_address", True), ("lat", False),
                  ("lng", False), ("contact_name", False), ("contact_phone", False), ("assigned_employee_email", True)],
    "people": [("name", True), ("email", True), ("role", True), ("phone", False), ("employee_code", False), ("manager_email", False),
               ("region", False), ("branch", False), ("department", False)],
}
EXAMPLE = {
    "meetings": ["Western Pharma Distributors", "Main", "2026-12-01", "10:30", 45, "high", "flexible", "siddharth.joshi@acme-demo.in", "Quarterly review"],
    "customers": ["Sunrise Traders", "Retail", "lead", "Head office", "Linking Road, Bandra West, Mumbai", 19.0607, 72.8362, "Priya Shah", "+91 98200 11111", "siddharth.joshi@acme-demo.in"],
    "people": ["Rohan Kapoor", "rohan.kapoor@example.com", "Field Employee", "+91 98200 22222", "FE-120", "sneha.patil@acme-demo.in", "West", "Mumbai", "Sales"],
}


def _kind(kind: str) -> str:
    if kind not in COLUMNS:
        raise HTTPException(status_code=404, detail="Import type must be meetings, customers or people")
    return kind


@router.get("/imports/{kind}/template")
async def template(kind: str, ctx: Ctx = Depends(get_ctx)):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    _kind(kind)
    wb = Workbook()
    ws = wb.active
    ws.title = kind.capitalize()
    ws.append([c for c, _ in COLUMNS[kind]])
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.append(EXAMPLE[kind])
    notes = wb.create_sheet("Notes")
    notes.append(["Required columns: " + ", ".join(c for c, req in COLUMNS[kind] if req)])
    notes.append(["Delete the example row before uploading. Max 2,000 rows. Dates YYYY-MM-DD, times HH:MM (24h)."])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="fieldpilot-{kind}-template.xlsx"'})


def _read(data: bytes, filename: str, kind: str) -> list[tuple[int, dict]]:
    if not (filename or "").lower().endswith(".xlsx") or not data.startswith(b"PK"):
        raise bad("Upload an Excel .xlsx file (use the template)")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise bad("This file couldn't be read as an Excel workbook")
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = [str(h or "").strip().lower() for h in next(it, [])]
    missing = [c for c, req in COLUMNS[kind] if req and c not in header]
    if missing:
        raise bad(f"Missing columns: {', '.join(missing)}")
    rows = []
    for n, vals in enumerate(it, start=2):
        rec = {h: (v.strip() if isinstance(v, str) else v) for h, v in zip(header, vals) if h}
        if all(v in (None, "") for v in rec.values()):
            continue
        rows.append((n, rec))
        if len(rows) > MAX_ROWS:
            raise bad(f"This file has more than {MAX_ROWS} rows. Split it and upload again.")
    if not rows:
        raise bad("The file has no data rows")
    return rows


def _s(v) -> str:
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d") if not hasattr(v, "hour") or (v.hour, v.minute) == (0, 0) else v.strftime("%H:%M")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


async def _lookups(ctx: Ctx) -> dict:
    users = await db.users.find({"company_id": ctx.company_id}, {"email": 1, "name": 1, "role": 1}).to_list(10000)
    return {
        "users": {u["email"].lower(): str(u["_id"]) for u in users},
        "regions": {r["name"].lower(): str(r["_id"]) async for r in db.regions.find({"company_id": ctx.company_id})},
        "branches": {b["name"].lower(): str(b["_id"]) async for b in db.branches.find({"company_id": ctx.company_id})},
        "departments": {b["name"].lower(): str(b["_id"]) async for b in db.departments.find({"company_id": ctx.company_id})},
        "customers": {(c["name"].strip().lower(), (s.get("address") or "").strip().lower()): (str(c["_id"]), s.get("id"), s.get("name"))
                      async for c in db.customers.find({"company_id": ctx.company_id, "deleted": {"$ne": True}}) for s in (c.get("sites") or [{}])},
        "customer_names": {},
    }


def _norm_choice(v: str, options: dict) -> Optional[str]:
    v = v.strip().lower()
    for k, label in options.items():
        key = k.value if hasattr(k, "value") else k
        if v in (key.lower(), str(label).lower()):
            return key
    return None


async def _validate(ctx: Ctx, kind: str, n: int, r: dict, lk: dict, seen: set) -> tuple[Optional[dict], list[str]]:
    errs: list[str] = []
    g = lambda k: _s(r.get(k))  # noqa: E731
    if kind == "customers":
        name, addr = g("name"), g("site_address")
        key = (name.lower(), addr.lower())
        if not name:
            errs.append("name is required")
        if not addr:
            errs.append("site_address is required")
        cats = crm.categories_for(ctx.company)
        cat = next((c for c in cats if c.lower() == g("category").lower()), None)
        if not cat:
            errs.append(f"category must be one of {', '.join(cats)}")
        status = _norm_choice(g("status") or "lead", crm.STATUSES)
        if not status:
            errs.append(f"status must be one of {', '.join(crm.STATUSES.values())}")
        lat, lng = None, None
        if g("lat") or g("lng"):
            try:
                lat, lng = float(g("lat")), float(g("lng"))
                if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                    raise ValueError
            except ValueError:
                errs.append("lat/lng must be valid coordinates")
        emp = g("assigned_employee_email").lower()
        if not emp:
            errs.append("assigned_employee_email is required")
        elif emp not in lk["users"]:
            errs.append(f"no user with email {emp}")
        if key in lk["customers"] or key in seen:
            errs.append("duplicate: a customer with this name and site address already exists")
        seen.add(key)
        payload = {"name": name, "category": cat, "status": status, "assigned_employee_id": lk["users"].get(emp) if emp else None,
                   "sites": [{"name": g("site_name") or "Main", "address": addr, "lat": lat, "lng": lng}],
                   "contacts": [{"name": g("contact_name"), "phone": g("contact_phone")}] if g("contact_name") else []}
    elif kind == "people":
        email = g("email").lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            errs.append("email is not valid")
        if not g("name"):
            errs.append("name is required")
        role = _norm_choice(g("role"), ROLE_LABELS)
        if not role:
            errs.append(f"role must be one of {', '.join(ROLE_LABELS.values())}")
        if email in lk["users"] or email in seen:
            errs.append(f"duplicate: {email} already exists")
        seen.add(email)
        mgr = g("manager_email").lower()
        if mgr and mgr not in lk["users"]:
            errs.append(f"no manager with email {mgr}")
        ids = {}
        for col, coll in (("region", "regions"), ("branch", "branches"), ("department", "departments")):
            v = g(col).lower()
            if v and v not in lk[coll]:
                errs.append(f"{col} '{g(col)}' not found")
            ids[col] = lk[coll].get(v) if v else None
        payload = {"name": g("name"), "email": email, "role": role, "phone": g("phone") or None, "employee_code": g("employee_code") or None,
                   "manager_id": lk["users"].get(mgr) if mgr else None, "region_ids": [ids["region"]] if ids["region"] else [],
                   "branch_id": ids["branch"], "department_id": ids["department"]}
    else:
        cust = g("customer").lower()
        matches = [(k, v) for k, v in lk["customers"].items() if k[0] == cust]
        site = g("site").lower()
        if site:
            matches = [(k, v) for k, v in matches if (v[2] or "").lower() == site] or matches
        if not matches:
            errs.append(f"customer '{g('customer')}' not found")
        d, t = g("date"), g("start_time")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            errs.append("date must be YYYY-MM-DD")
        if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", t):
            errs.append("start_time must be HH:MM")
        pr = (g("priority") or "medium").lower()
        if pr not in ("urgent", "high", "medium", "low"):
            errs.append("priority must be urgent, high, medium or low")
        timing = (g("timing") or "flexible").lower()
        if timing not in ("fixed", "flexible"):
            errs.append("timing must be fixed or flexible")
        try:
            dur = int(float(g("duration_min") or 30))
        except ValueError:
            dur, _ = 0, errs.append("duration_min must be a number")
        emp = g("employee_email").lower()
        if emp and emp not in lk["users"]:
            errs.append(f"no user with email {emp}")
        if ctx.role == FE and emp and lk["users"].get(emp) != ctx.user_id:
            errs.append("you can only import your own meetings")
        cid, sid = (matches[0][1][0], matches[0][1][1]) if matches else (None, None)
        payload = {"customer_id": cid, "site_id": sid, "date": d, "start_time": t.zfill(5), "duration_min": dur, "priority": pr,
                   "timing": timing, "employee_id": lk["users"].get(emp) if emp else None, "purpose": g("purpose"), "confirm_overlap": True}
    return (None if errs else payload), [f"Row {n}: {e}" for e in errs]


@router.post("/imports/{kind}/preview")
async def preview(kind: str, file: UploadFile = File(...), ctx: Ctx = Depends(get_ctx)):
    _kind(kind)
    if kind == "people" and ctx.role == FE:
        raise HTTPException(status_code=403, detail="Only managers can import people")
    rows = _read(await file.read(), file.filename, kind)
    lk = await _lookups(ctx)
    seen: set = set()
    valid, errors, out, invalid = [], [], [], []
    for n, r in rows:
        payload, errs = await _validate(ctx, kind, n, r, lk, seen)
        errors += errs
        if payload is None:
            invalid.append({"row": n, "reasons": [e.split(": ", 1)[-1] for e in errs]})
        out.append({"row": n, "values": {k: _s(v) for k, v in r.items()}, "errors": errs, "valid": payload is not None})
        if payload:
            valid.append({"row": n, "payload": payload})
    token = secrets.token_urlsafe(16)
    await db.import_previews.insert_one({"_id": token, "company_id": ctx.company_id, "user_id": ctx.user_id, "kind": kind,
                                         "filename": file.filename, "valid": valid, "invalid": invalid, "errors": errors, "used": False,
                                         "created_at": utcnow(), "expires_at": utcnow() + TTL})
    return {"token": token, "kind": kind, "total_rows": len(rows), "valid_rows": len(valid), "error_rows": len(rows) - len(valid),
            "errors": errors, "rows": out[:500]}


@router.post("/imports/confirm/{token}")
async def confirm(token: str, ctx: Ctx = Depends(get_ctx)):
    pv = await db.import_previews.find_one({"_id": token, "company_id": ctx.company_id, "user_id": ctx.user_id})
    if not pv or pv["expires_at"] < utcnow():
        raise HTTPException(status_code=404, detail="This preview has expired. Upload the file again.")
    if pv["used"]:
        raise bad("This import was already confirmed")
    await db.import_previews.update_one({"_id": token}, {"$set": {"used": True}})
    from routers import crm as crm_router
    from routers import users as users_router
    from routers import visits as visits_router
    created = 0
    # Rows rejected at preview are skipped too (BUG-P6-1); confirm-time failures are appended below.
    skipped = [f"Row {x['row']}: {'; '.join(x['reasons']) or 'invalid row'}" for x in pv.get("invalid", [])]
    from services import notify
    async with notify.grouped_new_visits(ctx.company_id, ctx.company.timezone):
        for item in pv["valid"]:
            p = item["payload"]
            try:
                if pv["kind"] == "customers":
                    await crm_router.create_customer(crm_router.CustomerIn(**p), ctx)
                elif pv["kind"] == "people":
                    await users_router.create_user(users_router.CreateUserIn(**p), ctx)
                else:
                    await visits_router.create_meeting(visits_router.MeetingIn(**{k: v for k, v in p.items() if v is not None}), ctx)
                created += 1
            except HTTPException as exc:
                skipped.append(f"Row {item['row']}: {exc.detail if isinstance(exc.detail, str) else 'skipped'}")
            except Exception as exc:  # validation errors from models
                skipped.append(f"Row {item['row']}: {str(exc).splitlines()[0][:160]}")
    await audit.record(ctx.company_id, audit.IMPORT_CONFIRMED, actor=ctx.actor(), target={"type": "import", "id": token, "name": pv["filename"]},
                       after={"kind": pv["kind"], "created": created, "skipped": len(skipped)})
    skipped.sort(key=lambda s: int(s.split(":", 1)[0].split()[1]))
    return {"created": created, "skipped": skipped, "skipped_count": len(skipped), "message": f"{created} imported, {len(skipped)} skipped"}
