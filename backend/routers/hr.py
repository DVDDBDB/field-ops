"""Phase 8 API: holidays, leave, breaks, expenses, approvals inbox, task types + custom forms, workload balancing."""
from datetime import date as date_cls, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, require_roles
from core.models import ADMIN, FE, SA, utcnow
from services import ai7, audit, crm, geo, hr, notify, reporting, webscope
from services import tracking as tr
from services.crm import to_oid
from services.people import bad
from services.visibility import ensure_visible, visible_user_ids

router = APIRouter(tags=["phase8"])
ADMINS = (SA, ADMIN)


def valid_date(d: str) -> str:
    try:
        return date_cls.fromisoformat(d).isoformat()
    except (TypeError, ValueError):
        raise bad("Use YYYY-MM-DD for the date")


def _today(ctx: Ctx) -> str:
    return geo.local_date(ctx.company.timezone, utcnow())


async def _team_ids(ctx: Ctx) -> list[str]:
    """People whose requests this manager may decide (scope minus self)."""
    return [i for i in await visible_user_ids(ctx) if i != ctx.user_id]


# ---------------- Holidays (REQ-342/343) ----------------
class HolidayIn(BaseModel):
    name: str
    date: str
    branch_ids: list[str] = []


@router.get("/holidays")
async def list_holidays(year: Optional[int] = None, ctx: Ctx = Depends(get_ctx)):
    flt = {"company_id": ctx.company_id, **({"date": {"$regex": f"^{year}-"}} if year else {})}
    return {"items": [{"id": str(h["_id"]), "name": h["name"], "date": h["date"], "branch_ids": h.get("branch_ids", []),
                       "is_demo": bool(h.get("is_demo"))} async for h in db.holidays.find(flt).sort("date", 1)]}


@router.post("/holidays", status_code=201)
async def add_holiday(body: HolidayIn, ctx: Ctx = Depends(require_roles(*ADMINS))):
    date_cls.fromisoformat(body.date)
    if not body.name.strip():
        raise bad("Enter a holiday name")
    res = await db.holidays.insert_one({"company_id": ctx.company_id, "name": body.name.strip(), "date": body.date, "branch_ids": body.branch_ids,
                                        "created_at": utcnow()})
    return {"id": str(res.inserted_id)}


@router.delete("/holidays/{hid}")
async def del_holiday(hid: str, ctx: Ctx = Depends(require_roles(*ADMINS))):
    await db.holidays.delete_one({"_id": to_oid(hid), "company_id": ctx.company_id})
    return {"ok": True}


# ---------------- Leave types + requests (REQ-344..348) ----------------
class LeaveTypeIn(BaseModel):
    name: str
    quota: Optional[float] = None
    active: bool = True


@router.get("/leave-types")
async def leave_types(ctx: Ctx = Depends(get_ctx)):
    await hr.ensure_leave_types(ctx.company_id)
    return {"items": [{"id": str(t["_id"]), "key": t["key"], "name": t["name"], "quota": t.get("quota"), "active": t["active"]}
                      async for t in db.leave_types.find({"company_id": ctx.company_id}).sort("created_at", 1)]}


@router.post("/leave-types", status_code=201)
async def add_leave_type(body: LeaveTypeIn, ctx: Ctx = Depends(require_roles(*ADMINS))):
    key = "".join(ch for ch in body.name.lower() if ch.isalnum())[:20] or "type"
    if await db.leave_types.find_one({"company_id": ctx.company_id, "key": key}):
        raise bad("A leave type with this name already exists", 409)
    await db.leave_types.insert_one({"company_id": ctx.company_id, "key": key, "name": body.name.strip(), "quota": body.quota,
                                     "active": body.active, "created_at": utcnow()})
    return await leave_types(ctx)


@router.patch("/leave-types/{tid}")
async def edit_leave_type(tid: str, body: LeaveTypeIn, ctx: Ctx = Depends(require_roles(*ADMINS))):
    t = await db.leave_types.find_one({"_id": to_oid(tid), "company_id": ctx.company_id})
    if not t:
        raise HTTPException(status_code=404, detail="Leave type not found")
    await db.leave_types.update_one({"_id": t["_id"]}, {"$set": {"name": body.name.strip(), "active": body.active,
                                                                "quota": None if t["key"] == "unpaid" else body.quota}})
    return await leave_types(ctx)


class LeaveIn(BaseModel):
    type_key: str
    from_date: str
    to_date: str
    half_day: Optional[str] = None  # first | second (single day only)
    reason: str = ""


@router.get("/leave/balances")
async def my_balances(user_id: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    uid = user_id or ctx.user_id
    if uid != ctx.user_id:
        await ensure_visible(ctx, uid)
    return {"year": int(_today(ctx)[:4]), "items": await hr.balances(ctx.company_id, uid, int(_today(ctx)[:4]))}


@router.get("/leave")
async def list_leave(status: Optional[str] = None, mine: bool = True, ctx: Ctx = Depends(get_ctx)):
    ids = [ctx.user_id] if mine or ctx.role == FE else await _team_ids(ctx)
    flt = {"company_id": ctx.company_id, "user_id": {"$in": ids}, **({"status": status} if status else {})}
    return {"items": [hr.leave_out(r) async for r in db.leave_requests.find(flt).sort("from", -1).limit(200)]}


@router.post("/leave", status_code=201)
async def apply_leave(body: LeaveIn, ctx: Ctx = Depends(get_ctx)):
    try:
        a, b = date_cls.fromisoformat(body.from_date), date_cls.fromisoformat(body.to_date)
    except ValueError:
        raise bad("Dates must be YYYY-MM-DD")
    if b < a:
        raise bad("The end date is before the start date")
    if body.half_day and (a != b or body.half_day not in ("first", "second")):
        raise bad("A half day must be a single date (first or second half)")
    await hr.ensure_leave_types(ctx.company_id)
    t = await db.leave_types.find_one({"company_id": ctx.company_id, "key": body.type_key, "active": True})
    if not t:
        raise bad("Choose a leave type")
    clash = await db.leave_requests.find_one({"user_id": ctx.user_id, "status": {"$in": ["pending", "approved"]},
                                              "from": {"$lte": body.to_date}, "to": {"$gte": body.from_date}})
    if clash:
        same_half = body.half_day and clash.get("half_day") and clash["from"] == clash["to"] == body.from_date and clash["half_day"] != body.half_day
        if not same_half:
            raise bad(f"Overlaps your leave on {hr.fmt(max(clash['from'], body.from_date))}")
    user = await db.users.find_one({"_id": to_oid(ctx.user_id)})
    days = await hr.count_days(ctx.company, user, body.from_date, body.to_date, body.half_day)
    if days <= 0:
        raise bad("Those dates are all holidays or non-working days")
    if t.get("quota") is not None:
        bal = next(x for x in await hr.balances(ctx.company_id, ctx.user_id, a.year) if x["key"] == t["key"])
        left = bal["remaining"] - bal["pending"]
        if days > left:
            raise bad(f"Only {left:g} {t['name']} days left")
    doc = {"company_id": ctx.company_id, "user_id": ctx.user_id, "user_name": ctx.user.name, "type_key": t["key"], "type_name": t["name"],
           "from": body.from_date, "to": body.to_date, "half_day": body.half_day, "days": days, "reason": body.reason.strip()[:300],
           "status": "pending", "created_at": utcnow()}
    doc["_id"] = (await db.leave_requests.insert_one(doc)).inserted_id
    if user.get("manager_id"):
        await notify.send(ctx.company_id, user["manager_id"], "approval", f"Leave request: {ctx.user.name}", hr.leave_out(doc)["label"],
                          link={"type": "approvals", "id": "leave"}, tz=ctx.company.timezone)
    return hr.leave_out(doc)


class DecideIn(BaseModel):
    decision: str  # approve | reject
    comment: str = ""
    approved_amount: Optional[float] = None
    reduce_reason: str = ""


async def _flag_meetings_on_leave(ctx: Ctx, r: dict) -> int:
    """REQ-348: meetings on approved leave days are flagged for the supervisor."""
    res = await db.meetings.update_many({"employee_id": r["user_id"], "date": {"$gte": r["from"], "$lte": r["to"]}, "status": "planned"},
                                        {"$set": {"leave_flag": "Employee on leave — reassign"}})
    return res.modified_count


@router.post("/leave/{lid}/decide")
async def decide_leave(lid: str, body: DecideIn, ctx: Ctx = Depends(get_ctx)):
    r = await db.leave_requests.find_one({"_id": to_oid(lid), "company_id": ctx.company_id})
    if not r:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if ctx.role == FE or r["user_id"] not in await _team_ids(ctx):
        raise HTTPException(status_code=403, detail="You can't decide this request")
    if r["status"] != "pending":
        raise bad("This request was already decided")
    if body.decision not in ("approve", "reject"):
        raise bad("Decision must be approve or reject")
    if body.decision == "reject" and not body.comment.strip():
        raise bad("Add a comment for the employee")
    status = "approved" if body.decision == "approve" else "rejected"
    res = await db.leave_requests.update_one({"_id": r["_id"], "status": "pending"}, {"$set": {"status": status, "comment": body.comment.strip(),
                                                                                               "decided_by": ctx.actor(), "decided_at": utcnow()}})
    if not res.modified_count:
        raise bad("This request was already decided")
    r["status"] = status
    flagged = await _flag_meetings_on_leave(ctx, r) if status == "approved" else 0
    await notify.send(ctx.company_id, r["user_id"], "approval", f"Leave {status}: {hr.leave_out(r)['label']}", body.comment.strip(),
                      link={"type": "leave", "id": lid}, tz=ctx.company.timezone)
    await audit.record(ctx.company_id, audit.LEAVE_DECIDED, actor=ctx.actor(), target={"type": "leave", "id": lid, "name": r["user_name"]},
                       after={"status": status, "days": r["days"], "type": r["type_name"]})
    return {**hr.leave_out(await db.leave_requests.find_one({"_id": r["_id"]})), "meetings_flagged": flagged}


@router.post("/leave/{lid}/cancel")
async def cancel_leave(lid: str, ctx: Ctx = Depends(get_ctx)):
    r = await db.leave_requests.find_one({"_id": to_oid(lid), "user_id": ctx.user_id})
    if not r:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if r["status"] not in ("pending", "approved") or (r["status"] == "approved" and r["from"] <= _today(ctx)):
        raise bad("Only pending or future leave can be cancelled")
    await db.leave_requests.update_one({"_id": r["_id"]}, {"$set": {"status": "cancelled", "cancelled_at": utcnow()}})
    await db.meetings.update_many({"employee_id": ctx.user_id, "date": {"$gte": r["from"], "$lte": r["to"]}}, {"$unset": {"leave_flag": ""}})
    return hr.leave_out(await db.leave_requests.find_one({"_id": r["_id"]}))


# ---------------- Breaks (REQ-349..352) ----------------
class BreakIn(BaseModel):
    kind: str = "Lunch"


@router.post("/attendance/break/start")
async def start_break(body: BreakIn, ctx: Ctx = Depends(get_ctx)):
    att = await tr.attendance_for(ctx.user_id, _today(ctx))
    if not att or att.get("check_out"):
        raise bad("Check in first to take a break")
    if hr.open_break(att):
        raise bad("You're already on a break")
    if body.kind not in hr.BREAK_KINDS:
        raise bad("Break type must be Lunch, Tea or Other")
    await db.attendance.update_one({"_id": att["_id"]}, {"$push": {"breaks": {"kind": body.kind, "start": utcnow(), "end": None}}})
    return await break_state(ctx)


@router.post("/attendance/break/end")
async def end_break(ctx: Ctx = Depends(get_ctx)):
    att = await tr.attendance_for(ctx.user_id, _today(ctx))
    b = hr.open_break(att)
    if not b:
        raise bad("You're not on a break")
    n = len(att["breaks"]) - 1
    await db.attendance.update_one({"_id": att["_id"]}, {"$set": {f"breaks.{n}.end": utcnow()}})
    return await break_state(ctx)


@router.get("/attendance/break")
async def break_state(ctx: Ctx = Depends(get_ctx)):
    att = await tr.attendance_for(ctx.user_id, _today(ctx))
    b = hr.open_break(att)
    tz = ctx.company.timezone
    return {"on_break": bool(b), "kind": b["kind"] if b else None, "since": geo.hhmm(tz, b["start"]) if b else None,
            "break_minutes": hr.break_minutes(att), "max_break_min": tr.settings_for(ctx.company)["max_break_min"],
            "breaks": [{"kind": x["kind"], "start": geo.hhmm(tz, x["start"]), "end": geo.hhmm(tz, x["end"]) if x.get("end") else None}
                       for x in (att or {}).get("breaks") or []]}


# ---------------- Expenses (REQ-353..363) ----------------
class ExpenseIn(BaseModel):
    type: str
    date: str
    amount: Optional[float] = None
    receipt_file_id: Optional[str] = None
    meeting_id: Optional[str] = None
    notes: str = ""


@router.get("/expenses/travel-allowance")
async def ta_preview(date: str, ctx: Ctx = Depends(get_ctx)):
    date = valid_date(date)
    km = await hr.tracked_km(ctx.company, ctx.user_id, date)
    if km is None:
        return {"available": False, "message": "No tracked distance for this day"}
    mode = ctx.user.travel_mode or "two_wheeler"  # per-employee vehicle; field staff default to two-wheeler
    rate = hr.rate_for(ctx.company, mode)
    return {"available": True, "km": km, "rate": rate, "travel_mode": "car" if mode == "car" else "two_wheeler", "amount": round(km * rate, 2)}


@router.post("/expenses", status_code=201)
async def submit_expense(body: ExpenseIn, ctx: Ctx = Depends(get_ctx)):
    if body.type not in hr.EXPENSE_TYPES:
        raise bad("Choose an expense type")
    try:
        date_cls.fromisoformat(body.date)
    except ValueError:
        raise bad("Date must be YYYY-MM-DD")
    if body.date > _today(ctx):
        raise bad("Expenses can't be in the future")
    doc = {"company_id": ctx.company_id, "user_id": ctx.user_id, "user_name": ctx.user.name, "type": body.type, "date": body.date,
           "meeting_id": body.meeting_id, "notes": body.notes.strip()[:500], "status": "submitted", "created_at": utcnow()}
    if body.type == "Travel allowance":
        if await db.expenses.find_one({"user_id": ctx.user_id, "type": "Travel allowance", "date": body.date, "status": {"$ne": "rejected"}}):
            raise bad(f"Travel allowance already claimed for {hr.fmt(body.date)}")
        ta = await ta_preview(body.date, ctx)
        if not ta["available"]:
            raise bad(ta["message"])
        doc.update({"km": ta["km"], "rate": ta["rate"], "travel_mode": ta["travel_mode"], "amount": ta["amount"]})  # km read-only (REQ-355)
    else:
        if not body.receipt_file_id:
            raise bad("Attach a receipt")
        f = await db.files.find_one({"_id": to_oid(body.receipt_file_id), "company_id": ctx.company_id, "uploader.id": ctx.user_id, "is_deleted": False})
        if not f:
            raise bad("Attach a receipt")
        if body.amount is None or body.amount <= 0:
            raise bad("Enter the amount")
        doc.update({"amount": round(float(body.amount), 2), "receipt_file_id": body.receipt_file_id})
    lim = hr.policy_limit(ctx.company, body.type)
    if lim is not None:
        same_day = await db.expenses.find({"user_id": ctx.user_id, "type": body.type, "date": body.date, "status": {"$ne": "rejected"}},
                                          {"amount": 1}).to_list(500)
        day_total = sum(e["amount"] for e in same_day)
        doc.update({"limit": lim, "over_limit": day_total + doc["amount"] > lim})
    doc["_id"] = (await db.expenses.insert_one(doc)).inserted_id
    user = await db.users.find_one({"_id": to_oid(ctx.user_id)})
    if user.get("manager_id"):
        await notify.send(ctx.company_id, user["manager_id"], "approval", f"Expense: {ctx.user.name} · {body.type} ₹{doc['amount']:g}",
                          "Over policy limit" if doc.get("over_limit") else "", link={"type": "approvals", "id": "expenses"}, tz=ctx.company.timezone)
    return hr.expense_out(doc, ctx.company.timezone)


@router.get("/expenses")
async def list_expenses(status: Optional[str] = None, mine: bool = True, ctx: Ctx = Depends(get_ctx)):
    ids = [ctx.user_id] if mine or ctx.role == FE else await _team_ids(ctx)
    flt = {"company_id": ctx.company_id, "user_id": {"$in": ids}, **({"status": status} if status else {})}
    tz = ctx.company.timezone
    return {"items": [hr.expense_out(e, tz) async for e in db.expenses.find(flt).sort("date", -1).limit(300)]}


@router.post("/expenses/{eid}/decide")
async def decide_expense(eid: str, body: DecideIn, ctx: Ctx = Depends(get_ctx)):
    e = await db.expenses.find_one({"_id": to_oid(eid), "company_id": ctx.company_id})
    if not e:
        raise HTTPException(status_code=404, detail="Expense not found")
    if ctx.role == FE or e["user_id"] not in await _team_ids(ctx):
        raise HTTPException(status_code=403, detail="You can't decide this expense")
    if e["status"] != "submitted":
        raise bad("This expense was already decided")
    if body.decision not in ("approve", "reject"):
        raise bad("Decision must be approve or reject")
    upd = {"decided_by": ctx.actor(), "decided_at": utcnow(), "comment": body.comment.strip()}
    if body.decision == "reject":
        if not body.comment.strip():
            raise bad("Add a comment for the employee")
        upd["status"] = "rejected"
    else:
        upd["status"] = "approved"
        if body.approved_amount is not None and body.approved_amount < e["amount"]:
            if body.approved_amount <= 0 or not body.reduce_reason.strip():
                raise bad("Give a reason for the reduced amount")
            upd.update({"approved_amount": round(body.approved_amount, 2), "reduce_reason": body.reduce_reason.strip()})
        else:
            upd["approved_amount"] = e["amount"]
    res = await db.expenses.update_one({"_id": e["_id"], "status": "submitted"}, {"$set": upd})
    if not res.modified_count:
        raise bad("This expense was already decided")
    amt = upd.get("approved_amount", e["amount"])
    await notify.send(ctx.company_id, e["user_id"], "approval", f"Expense {upd['status']}: {e['type']} ₹{amt:g}", upd["comment"] or upd.get("reduce_reason", ""),
                      link={"type": "expense", "id": eid}, tz=ctx.company.timezone)
    await audit.record(ctx.company_id, audit.EXPENSE_DECIDED, actor=ctx.actor(), target={"type": "expense", "id": eid, "name": e["user_name"]},
                       before={"amount": e["amount"]}, after={"status": upd["status"], "approved_amount": upd.get("approved_amount")})
    return hr.expense_out(await db.expenses.find_one({"_id": e["_id"]}), ctx.company.timezone)


class PaidIn(BaseModel):
    reference: str
    paid_date: str


@router.post("/expenses/{eid}/paid")
async def mark_paid(eid: str, body: PaidIn, ctx: Ctx = Depends(get_ctx)):
    if ctx.role not in ADMINS:
        raise HTTPException(status_code=403, detail="Only Admins can mark expenses Paid")
    e = await db.expenses.find_one({"_id": to_oid(eid), "company_id": ctx.company_id})
    if not e:
        raise HTTPException(status_code=404, detail="Expense not found")
    if e["status"] != "approved":
        raise bad("Only approved expenses can be marked Paid")
    if not body.reference.strip():
        raise bad("Enter the payment reference")
    await db.expenses.update_one({"_id": e["_id"], "status": "approved"}, {"$set": {"status": "paid", "paid_ref": body.reference.strip(),
                                                                                   "paid_date": body.paid_date, "paid_by": ctx.actor()}})
    await notify.send(ctx.company_id, e["user_id"], "approval", f"Expense paid: {e['type']} ₹{e.get('approved_amount', e['amount']):g}",
                      f"Ref {body.reference.strip()}", link={"type": "expense", "id": eid}, tz=ctx.company.timezone)
    await audit.record(ctx.company_id, audit.EXPENSE_PAID, actor=ctx.actor(), target={"type": "expense", "id": eid, "name": e["user_name"]},
                       after={"reference": body.reference.strip(), "paid_date": body.paid_date})
    return hr.expense_out(await db.expenses.find_one({"_id": e["_id"]}), ctx.company.timezone)


async def _expense_report(ctx: Ctx, d0: str, d1: str, employee_id: Optional[str]) -> dict:
    ids = await visible_user_ids(ctx)
    if employee_id:
        await ensure_visible(ctx, employee_id)
        ids = [employee_id]
    rows = []
    async for e in db.expenses.find({"company_id": ctx.company_id, "user_id": {"$in": ids}, "date": {"$gte": d0, "$lte": d1}}).sort("date", 1):
        rows.append({"date": e["date"], "employee": e["user_name"] + (" (Demo)" if e.get("is_demo") else ""), "type": e["type"],
                     "amount": e["amount"], "approved_amount": e.get("approved_amount"), "status": e["status"].capitalize(),
                     "km": e.get("km"), "over_limit": "Yes" if e.get("over_limit") else "", "paid_ref": e.get("paid_ref") or ""})
    def amt(r):  # approved/paid totals use the approved amount (may be reduced)
        return r["approved_amount"] if r["status"].lower() in ("approved", "paid") and r["approved_amount"] is not None else r["amount"]
    by_status = {s: round(sum(amt(r) for r in rows if r["status"].lower() == s), 2) for s in ("submitted", "approved", "rejected", "paid")}
    return {"from": d0, "to": d1, "rows": rows, "by_status": by_status,
            "columns": [["date", "Date"], ["employee", "Employee"], ["type", "Type"], ["amount", "Amount ₹"], ["approved_amount", "Approved ₹"],
                        ["status", "Status"], ["km", "km"], ["over_limit", "Over limit"], ["paid_ref", "Payment ref"]],
            "totals": {"amount": round(sum(r["amount"] for r in rows), 2), "approved_amount": round(sum(r["approved_amount"] or 0 for r in rows), 2)}}


@router.get("/reports/expenses")
async def expense_report(range: str = "month", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                         employee_id: Optional[str] = None, format: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    rep = await _expense_report(ctx, d0, d1, employee_id)
    if format == "pdf":
        return Response(reporting.to_pdf(ctx, "Expenses", d0, d1, rep), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="expenses_{d0}_{d1}.pdf"'})
    if format == "xlsx":
        return Response(reporting.to_xlsx(ctx, "Expenses", d0, d1, rep), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="expenses_{d0}_{d1}.xlsx"'})
    return rep


# ---------------- Approvals inbox (REQ-364) ----------------
@router.get("/approvals")
async def approvals(ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Approvals are for managers")
    ids = await _team_ids(ctx)
    tz = ctx.company.timezone
    plans = [{"id": f"{p['employee_id']}:{p['date']}", "employee_id": p["employee_id"], "employee": p.get("employee_name"), "date": p["date"],
              "stops": len(p.get("order") or [])}
             async for p in db.plans.find({"company_id": ctx.company_id, "employee_id": {"$in": ids}, "status": "submitted"}).sort("date", 1)]
    names = {str(u["_id"]): u["name"] async for u in db.users.find({"_id": {"$in": [to_oid(p["employee_id"]) for p in plans]}}, {"name": 1})}
    for p in plans:
        p["employee"] = p["employee"] or names.get(p["employee_id"], "")
    leave = [hr.leave_out(r) async for r in db.leave_requests.find({"company_id": ctx.company_id, "user_id": {"$in": ids}, "status": "pending"}).sort("from", 1)]
    exp = [hr.expense_out(e, tz) async for e in db.expenses.find({"company_id": ctx.company_id, "user_id": {"$in": ids}, "status": "submitted"}).sort("date", 1)]
    return {"plans": plans, "leave": leave, "expenses": exp, "counts": {"plans": len(plans), "leave": len(leave), "expenses": len(exp),
                                                                         "total": len(plans) + len(leave) + len(exp)}}


# ---------------- Task types + custom forms (REQ-365..372) ----------------
FIELD_TYPES = {"short_text", "long_text", "number", "dropdown", "multi_select", "checkbox", "date", "photo", "signature"}


async def ensure_task_types(company_id: str) -> str:
    t = await db.task_types.find_one({"company_id": company_id, "is_default": True})
    if not t:
        t = {"company_id": company_id, "name": "Visit", "colour": "#2B4232", "default_duration": 30, "form_id": None, "active": True,
             "is_default": True, "created_at": utcnow()}
        t["_id"] = (await db.task_types.insert_one(t)).inserted_id
    await db.meetings.update_many({"company_id": company_id, "task_type_id": {"$exists": False}}, {"$set": {"task_type_id": str(t["_id"])}})
    return str(t["_id"])


def tt_out(t: dict) -> dict:
    return {"id": str(t["_id"]), "name": t["name"], "colour": t.get("colour"), "default_duration": t.get("default_duration"),
            "form_id": t.get("form_id"), "active": t.get("active", True), "is_default": bool(t.get("is_default"))}


class TaskTypeIn(BaseModel):
    name: str
    colour: str = "#2B4232"
    default_duration: int = 30
    form_id: Optional[str] = None
    active: bool = True


@router.get("/task-types")
async def task_types(ctx: Ctx = Depends(get_ctx)):
    await ensure_task_types(ctx.company_id)
    return {"items": [tt_out(t) async for t in db.task_types.find({"company_id": ctx.company_id}).sort("created_at", 1)]}


@router.post("/task-types", status_code=201)
async def add_task_type(body: TaskTypeIn, ctx: Ctx = Depends(require_roles(*ADMINS))):
    doc = {"company_id": ctx.company_id, **body.model_dump(), "is_default": False, "created_at": utcnow()}
    doc["_id"] = (await db.task_types.insert_one(doc)).inserted_id
    return tt_out(doc)


@router.patch("/task-types/{tid}")
async def edit_task_type(tid: str, body: TaskTypeIn, ctx: Ctx = Depends(require_roles(*ADMINS))):
    res = await db.task_types.update_one({"_id": to_oid(tid), "company_id": ctx.company_id}, {"$set": body.model_dump()})
    if not res.matched_count:
        raise HTTPException(status_code=404, detail="Task type not found")
    return tt_out(await db.task_types.find_one({"_id": to_oid(tid)}))


class FieldIn(BaseModel):
    id: Optional[str] = None
    label: str
    type: str
    required: bool = False
    options: list[str] = []


class FormIn(BaseModel):
    name: str
    fields: list[FieldIn]


def _fields(fields: list[FieldIn]) -> list[dict]:
    out = []
    for i, f in enumerate(fields):
        if f.type not in FIELD_TYPES:
            raise bad(f"Unknown field type: {f.type}")
        if f.type in ("dropdown", "multi_select") and not f.options:
            raise bad(f"Add options for {f.label}")
        out.append({"id": f.id or f"f{i + 1}", "label": f.label.strip(), "type": f.type, "required": f.required, "options": f.options})
    return out


def form_out(f: dict, version: Optional[int] = None) -> dict:
    v = next((x for x in f["versions"] if x["version"] == (version or f["current_version"])), f["versions"][-1])
    return {"id": str(f["_id"]), "name": f["name"], "version": v["version"], "version_id": f"{f['_id']}:{v['version']}", "fields": v["fields"],
            "versions": [x["version"] for x in f["versions"]]}


@router.get("/forms")
async def list_forms(ctx: Ctx = Depends(get_ctx)):
    return {"items": [form_out(f) async for f in db.forms.find({"company_id": ctx.company_id})]}


@router.post("/forms", status_code=201)
async def add_form(body: FormIn, ctx: Ctx = Depends(require_roles(*ADMINS))):
    doc = {"company_id": ctx.company_id, "name": body.name.strip(), "current_version": 1,
           "versions": [{"version": 1, "fields": _fields(body.fields), "at": utcnow()}], "created_at": utcnow()}
    doc["_id"] = (await db.forms.insert_one(doc)).inserted_id
    return form_out(doc)


@router.put("/forms/{fid}")
async def edit_form(fid: str, body: FormIn, ctx: Ctx = Depends(require_roles(*ADMINS))):
    """REQ-370: every edit publishes a new version; past reports keep theirs."""
    f = await db.forms.find_one({"_id": to_oid(fid), "company_id": ctx.company_id})
    if not f:
        raise HTTPException(status_code=404, detail="Form not found")
    v = f["current_version"] + 1
    await db.forms.update_one({"_id": f["_id"]}, {"$set": {"name": body.name.strip(), "current_version": v},
                                                  "$push": {"versions": {"version": v, "fields": _fields(body.fields), "at": utcnow()}}})
    return form_out(await db.forms.find_one({"_id": f["_id"]}))


@router.get("/meetings/{mid}/form")
async def meeting_form(mid: str, ctx: Ctx = Depends(get_ctx)):
    m = await crm.ensure_meeting(ctx, mid)
    custom = (m.get("report") or {}).get("custom")
    if custom:  # submitted: show the version it was filled with
        f = await db.forms.find_one({"_id": to_oid(custom["form_id"])})
        return {"form": form_out(f, custom["version"]) if f else None, "answers": custom["answers"], "submitted": True}
    form = await form_for_meeting(m)
    return {"form": form, "answers": {}, "submitted": False}


async def form_for_meeting(m: dict) -> Optional[dict]:
    tid = m.get("task_type_id")
    t = await db.task_types.find_one({"_id": to_oid(tid)}) if tid else None
    if not t or not t.get("form_id"):
        return None
    f = await db.forms.find_one({"_id": to_oid(t["form_id"])})
    return form_out(f) if f else None


def validate_answers(form: dict, answers: dict, file_ids: Optional[set] = None) -> dict:
    """REQ-369: required fields are enforced server-side. Photo/signature answers must be files on this meeting."""
    clean = {}
    for f in form["fields"]:
        v = answers.get(f["id"])
        empty = v in (None, "", [], False) if f["type"] != "number" else v in (None, "")
        if f["required"] and empty:
            raise bad(f"Fill in {f['label']}")
        if empty:
            continue
        if f["type"] == "number":
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise bad(f"{f['label']} must be a number")
        if f["type"] in ("photo", "signature") and file_ids is not None and v not in file_ids:
            raise bad(f"Attach {f['label']} again")
        if f["type"] == "dropdown" and v not in f["options"]:
            raise bad(f"Choose a valid option for {f['label']}")
        if f["type"] == "multi_select" and (not isinstance(v, list) or any(x not in f["options"] for x in v)):
            raise bad(f"Choose valid options for {f['label']}")
        clean[f["id"]] = v
    return {"form_id": form["id"], "version": form["version"], "version_id": form["version_id"], "answers": clean,
            "labels": {f["id"]: f["label"] for f in form["fields"]}}


# ---------------- Workload balancing (REQ-373..377) ----------------
def _anchors(user: dict, ms: list[dict]) -> list[dict]:
    pts = [{"lat": m["lat"], "lng": m["lng"]} for m in ms if m.get("lat") is not None]
    hb = user.get("home_base") or {}
    if hb.get("lat") is not None:
        pts.append({"lat": hb["lat"], "lng": hb["lng"]})
    return pts


def _avg_km(picks: list[dict], anchors: list[dict]) -> Optional[float]:
    if not picks or not anchors:
        return None
    return sum(min(geo.haversine_m(m["lat"], m["lng"], a["lat"], a["lng"]) for a in anchors) for m in picks) / len(picks) / 1000


async def detect_workload(ctx: Ctx, d: str) -> list[dict]:
    """REQ-373/374 deterministic: overloaded (gap >= 3 visits) or on-leave employees → the nearest available teammate."""
    people = {str(p["_id"]): p for p in await webscope.people(ctx, include_inactive=False)}
    leave = await hr.leave_user_ids(ctx.company_id, d)
    ms: dict = {k: [] for k in people}
    async for m in db.meetings.find({"company_id": ctx.company_id, "date": d, "status": "planned", "employee_id": {"$in": list(people)}}):
        if m.get("lat") is not None:
            ms[m["employee_id"]].append(m)
    recs, used = [], set()
    for giver, gms in sorted(ms.items(), key=lambda kv: -len(kv[1])):
        movable = [m for m in gms if m["timing"] != "fixed"]  # Fixed meetings are never moved
        over_leave = giver in leave
        if not movable or giver in used:
            continue
        best = None
        for recv, rms in ms.items():
            if recv == giver or recv in leave or recv in used:
                continue
            gap = len(gms) - len(rms)
            if not over_leave and gap < 3:
                continue
            anchors = _anchors(people[recv], rms)
            n = len(movable) if over_leave else gap // 2
            picks = sorted(movable, key=lambda m: _avg_km([m], anchors) or 0)[:n] if anchors else movable[:n]
            dist = _avg_km(picks, anchors)
            if best is None or (dist is not None and (best[0] is None or dist < best[0])):
                best = (dist, recv, picks)
        if not best:
            continue
        dist, recv, picks = best
        ghb = people[giver].get("home_base") or {}
        own = _avg_km(picks, [ghb] if ghb.get("lat") is not None else _anchors(people[giver], [m for m in gms if m not in picks]))
        closer = round(own - dist) if own is not None and dist is not None and own - dist >= 1 else None
        names = [p.get("site_name") or p["customer_name"] for p in picks]
        area = max(set(names), key=names.count)  # most common area among the moved visits
        g, r = people[giver]["name"], people[recv]["name"]
        recs.append({"id": f"{giver}>{recv}", "from": {"id": giver, "name": g, "visits": len(gms), "on_leave": over_leave},
                     "to": {"id": recv, "name": r, "visits": len(ms[recv])}, "count": len(picks), "km_closer": closer, "area": area,
                     "moves": [{"meeting_id": str(m["_id"]), "customer": m["customer_name"], "start_time": m["start_time"]} for m in picks],
                     "line": f"Move {len(picks)} visits from {g} ({len(gms)} visits) to {r} ({len(ms[recv])} visits)"
                             + (f", {closer} km closer" if closer else "") + (f" — {g} is on leave" if over_leave else "")})
        used.update({giver, recv})
        if len(recs) >= 5:
            break
    return recs


@router.get("/workload")
async def workload(date: str = "tomorrow", ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Workload balancing is for managers")
    d = (date_cls.fromisoformat(_today(ctx)) + timedelta(days=1)).isoformat() if date == "tomorrow" else valid_date(date)
    recs = await detect_workload(ctx, d)
    if recs and webscope.ai_enabled(ctx.company, "assistant"):
        payload = [{"id": r["id"], "from": r["from"]["name"], "from_visits": r["from"]["visits"], "to": r["to"]["name"],
                    "to_visits": r["to"]["visits"], "count": r["count"], "km_closer": r["km_closer"], "area": r["area"],
                    "on_leave": r["from"]["on_leave"]} for r in recs]
        out = await ai7.json_out("You word workload-balancing recommendations for an Indian field-sales manager, one sentence each.", payload,
                                 'Return {"items":[{"id":"...","line":"..."}]}. Always use full names exactly as given, e.g. "Move 3 Lajpat Nagar visits from Rahul Yadav (7 visits) to Pooja Verma (2 visits), 12 km closer".')
        for x in (out or {}).get("items", []):
            r = next((r for r in recs if r["id"] == x.get("id")), None)
            if r and x.get("line") and r["from"]["name"] in x["line"] and r["to"]["name"] in x["line"] \
                    and not ai7.unsupported_numbers(x["line"], payload):
                r["line"] = x["line"]
    return {"date": d, "items": recs, "message": None if recs else "Workload looks balanced for this day"}


class MoveIn(BaseModel):
    meeting_id: str
    to_employee_id: str


class ApplyIn(BaseModel):
    moves: list[MoveIn]
    confirm: bool = False


@router.post("/workload/apply")
async def apply_workload(body: ApplyIn, ctx: Ctx = Depends(get_ctx)):
    """REQ-375/376: first call (confirm=false) previews the exact reassignments; confirm=true executes with Phase 5 rules."""
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Workload balancing is for managers")
    preview = []
    for mv in body.moves:
        m = await crm.ensure_meeting(ctx, mv.meeting_id)
        emp = await ensure_visible(ctx, mv.to_employee_id)
        ok = m["timing"] != "fixed" and m["status"] == "planned"
        preview.append({"meeting_id": mv.meeting_id, "customer": m["customer_name"], "time": m["start_time"], "from": m.get("employee_name"),
                        "to": emp.name, "allowed": ok, "reason": None if ok else ("Fixed meetings are never moved" if m["timing"] == "fixed" else "Not planned")})
    if not body.confirm:
        return {"confirm_required": True, "changes": preview}
    from routers import dispatch as D
    done, skipped = [], []
    async with notify.grouped_new_visits(ctx.company_id, ctx.company.timezone):
        for mv, p in zip(body.moves, preview):
            if not p["allowed"]:
                skipped.append(p)
                continue
            try:
                await D.assign(mv.meeting_id, D.AssignIn(employee_id=mv.to_employee_id), ctx)
                done.append(p)
            except HTTPException as exc:
                skipped.append({**p, "reason": exc.detail if isinstance(exc.detail, str) else "Could not reassign"})
    await audit.record(ctx.company_id, audit.AI_WORKLOAD, actor=ctx.actor(), target={"type": "workload", "id": _today(ctx)},
                       after={"moved": len(done), "skipped": len(skipped), "changes": done})
    return {"moved": done, "skipped": skipped, "message": f"{len(done)} reassigned, {len(skipped)} skipped"}


@router.get("/reports/visit-forms")
async def visit_forms_report(range: str = "week", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                             task_type_id: Optional[str] = None, format: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    """REQ-371: custom-form answers in Visits exports — one row per completed visit, one column per field label."""
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    extra = {"report.custom": {"$ne": None}, **({"task_type_id": task_type_id} if task_type_id else {})}
    ms = await reporting.meetings_in(ctx, d0, d1, {}, extra)
    labels: dict = {}
    rows = []
    for m in ms:
        cu = (m.get("report") or {}).get("custom")
        if not cu:
            continue
        labels.update(cu.get("labels") or {})
        row = {"date": m["date"], "employee": m.get("employee_name") or "", "customer": m["customer_name"], "form_version": cu["version"]}
        for k, v in cu["answers"].items():
            row[f"f_{k}"] = ", ".join(v) if isinstance(v, list) else ("Yes" if v is True else ("Attached" if isinstance(v, str) and len(v) == 24 and all(c in "0123456789abcdef" for c in v) else v))
        rows.append(row)
    rep = {"from": d0, "to": d1, "rows": rows, "totals": {"rows": len(rows)},
           "columns": [["date", "Date"], ["employee", "Employee"], ["customer", "Customer"], ["form_version", "Form version"]] +
                      [[f"f_{k}", v] for k, v in labels.items()]}
    if format == "pdf":
        return Response(reporting.to_pdf(ctx, "Visit form answers", d0, d1, rep), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="visit_forms_{d0}_{d1}.pdf"'})
    if format == "xlsx":
        return Response(reporting.to_xlsx(ctx, "Visit form answers", d0, d1, rep), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="visit_forms_{d0}_{d1}.xlsx"'})
    return rep
