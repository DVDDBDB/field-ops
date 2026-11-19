"""Urgent assignment, reassignment, dispatcher, Accept / Can't take it (Phase 5)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, to_oid
from core.models import FE, RM, User, utcnow
from routers.visits import detail
from services import audit, crm, dispatch, notify
from services.people import bad
from services.visibility import ensure_visible

router = APIRouter(tags=["dispatch"])


def manager_only(ctx: Ctx) -> None:
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Only managers can assign or dispatch meetings")


async def target(ctx: Ctx, employee_id: str) -> User:
    emp = await ensure_visible(ctx, employee_id)  # 403 out of scope (REQ-214), 404 other company
    if emp.role != FE or emp.status != "active":
        raise bad("Choose an active field employee")
    return emp


async def planned_meeting(ctx: Ctx, mid: str) -> dict:
    m = await crm.ensure_meeting(ctx, mid)
    if m["status"] != "planned":
        raise bad("Only planned meetings can be assigned")
    return m


@router.post("/meetings/{mid}/dispatch/candidates")
async def find_best(mid: str, ctx: Ctx = Depends(get_ctx)):
    """REQ-206..210: ranks only; never assigns (REQ-212)."""
    manager_only(ctx)
    m = await planned_meeting(ctx, mid)
    res = await dispatch.rank(ctx, m)
    did = None
    if res["candidates"]:
        ins = await db.dispatches.insert_one({"company_id": ctx.company_id, "meeting_id": mid, "candidates": res["candidates"],
                                              "created_by": ctx.actor(), "created_at": utcnow(), "chosen": None})
        did = str(ins.inserted_id)
    return {**res, "dispatch_id": did}


class AssignIn(BaseModel):
    employee_id: str
    dispatch_id: Optional[str] = None
    assign_anyway: bool = False


@router.post("/meetings/{mid}/assign/preview")
async def assign_preview(mid: str, body: AssignIn, ctx: Ctx = Depends(get_ctx)):
    manager_only(ctx)
    m = await planned_meeting(ctx, mid)
    emp = await target(ctx, body.employee_id)
    return await dispatch.preview(ctx.company, emp, m)


async def supervisors_of(emp: User) -> list[str]:
    ids = [i for i in [emp.manager_id, *emp.additional_supervisor_ids] if i]
    if emp.manager_id:
        sup = await db.users.find_one({"_id": to_oid(emp.manager_id)}, {"manager_id": 1})
        if sup and sup.get("manager_id"):
            rm = await db.users.find_one({"_id": to_oid(sup["manager_id"])}, {"role": 1})
            if rm and rm.get("role") == RM:
                ids.append(sup["manager_id"])
    return list(dict.fromkeys(ids))


@router.post("/meetings/{mid}/assign")
async def assign(mid: str, body: AssignIn, ctx: Ctx = Depends(get_ctx)):
    """Assign or reassign (A→B). Inserts into the new employee's route (REQ-199/200/211/215)."""
    manager_only(ctx)
    m = await planned_meeting(ctx, mid)
    emp = await target(ctx, body.employee_id)
    tz = ctx.company.timezone
    prev_emp = m.get("employee_id")
    if prev_emp == emp.id and not (m.get("urgent") or {}).get("status") == "declined":
        raise bad(f"This meeting is already assigned to {emp.name}")
    pv = await dispatch.preview(ctx.company, emp, m)
    if pv["conflicts"] and not body.assign_anyway:
        raise HTTPException(status_code=409, detail=pv["conflicts"][0])
    now = utcnow()
    urgent = m["priority"] == "urgent"
    label = f"Assigned to {emp.name} by {ctx.user.name}" if not prev_emp else f"Reassigned from {m['employee_name']} to {emp.name} by {ctx.user.name}"
    await db.meetings.update_one({"_id": m["_id"]}, {
        "$set": {"employee_id": emp.id, "employee_name": emp.name, "dispatch_owner_id": ctx.user_id, "updated_at": now,
                 "urgent": {"status": "pending", "assigned_by": ctx.actor(), "at": now, "reason": None} if urgent else None},
        "$push": {"history": crm.hist("assigned", label, ctx.actor(), now)}})
    plan = await dispatch.plans.get_plan(ctx.company, emp, m["date"])
    await db.plans.update_one({"_id": plan["_id"]}, {"$set": {"order": pv["order"], "updated_at": now},
                                                      "$pull": {"excluded": mid}})
    if prev_emp and prev_emp != emp.id:
        await db.plans.update_many({"employee_id": prev_emp, "date": m["date"]}, {"$pull": {"order": mid}})
        await notify.send(ctx.company_id, prev_emp, "meeting_reassigned", f"Meeting reassigned: {m['customer_name']}",
                          f"Moved to {emp.name}", link={"type": "plan", "id": prev_emp, "date": m["date"]}, tz=tz)
    await notify.resolve_actions(ctx.company_id, mid)  # earlier Accept/Can't take it buttons (e.g. A's) go away
    if urgent:
        await notify.send(ctx.company_id, emp.id, "urgent_assigned", f"Urgent visit assigned: {m['customer_name']}",
                          pv["origin_note"] if pv["is_today"] else m.get("purpose", ""), link={"type": "meeting", "id": mid},
                          actions=["accept", "decline"], tz=tz)
    elif emp.id != ctx.user_id:
        await notify.new_visit(ctx.company_id, emp.id, m, tz)
    if pv["conflicts"]:
        for sid in await supervisors_of(emp):
            for x in pv["conflict_details"]:
                await notify.send(ctx.company_id, sid, "fixed_at_risk", f"Fixed meeting at risk: {x['name']} {x['fixed_start']}",
                                  f"{emp.name} was given an urgent visit by {ctx.user.name}", link={"type": "meeting", "id": x["stop_id"]}, tz=tz)
    after = {"employee": emp.name, "from": m.get("employee_name"), "assign_anyway": body.assign_anyway, "conflicts": pv["conflicts"]}
    if body.dispatch_id:
        d = await db.dispatches.find_one({"_id": to_oid(body.dispatch_id), "company_id": ctx.company_id, "meeting_id": mid})
        if d:
            await db.dispatches.update_one({"_id": d["_id"]}, {"$set": {"chosen": emp.id, "chosen_at": now}})
            await audit.record(ctx.company_id, audit.AI_DISPATCH_ACCEPTED, actor=ctx.actor(),
                               target={"type": "meeting", "id": mid, "name": m["customer_name"]}, after=after,
                               meta={"candidates": [{"rank": c["rank"], "id": c["employee"]["id"], "name": c["employee"]["name"],
                                                     "score": c["score"], "reason": c["reason"]} for c in d["candidates"]],
                                     "chosen": {"id": emp.id, "name": emp.name}})
    else:
        await audit.record(ctx.company_id, audit.MEETING_ASSIGNED, actor=ctx.actor(),
                           target={"type": "meeting", "id": mid, "name": m["customer_name"]}, after=after)
    return {"meeting": await detail(ctx, await db.meetings.find_one({"_id": m["_id"]})), "preview": pv}


async def answering(ctx: Ctx, mid: str) -> dict:
    m = await crm.ensure_meeting(ctx, mid)
    if m.get("employee_id") != ctx.user_id:
        raise HTTPException(status_code=403, detail="Only the assigned employee can do this")
    if m["status"] != "planned":
        raise bad("This visit is no longer planned")
    if (m.get("urgent") or {}).get("status") != "pending":
        raise bad("This urgent visit was already answered")
    return m


@router.post("/meetings/{mid}/urgent/accept")
async def accept(mid: str, ctx: Ctx = Depends(get_ctx)):
    m = await answering(ctx, mid)
    now = utcnow()
    await db.meetings.update_one({"_id": m["_id"]}, {"$set": {"urgent.status": "accepted", "urgent.answered_at": now},
                                                     "$push": {"history": crm.hist("accepted", f"Accepted by {ctx.user.name}", ctx.actor(), now)}})
    await notify.resolve_actions(ctx.company_id, mid)
    await notify.send(ctx.company_id, m.get("dispatch_owner_id"), "urgent_accepted", f"{ctx.user.name} accepted: {m['customer_name']}",
                      link={"type": "meeting", "id": mid}, tz=ctx.company.timezone)
    return await detail(ctx, await db.meetings.find_one({"_id": m["_id"]}))


class DeclineIn(BaseModel):
    reason: str


@router.post("/meetings/{mid}/urgent/decline")
async def decline(mid: str, body: DeclineIn, ctx: Ctx = Depends(get_ctx)):
    reason = body.reason.strip()
    if not reason:
        raise bad("Add a reason")
    m = await answering(ctx, mid)
    now = utcnow()
    await db.meetings.update_one({"_id": m["_id"]}, {
        "$set": {"employee_id": None, "employee_name": None, "urgent.status": "declined", "urgent.reason": reason,
                 "urgent.declined_by": ctx.actor(), "urgent.answered_at": now, "updated_at": now},
        "$push": {"history": crm.hist("declined", f"{ctx.user.name} can't take it", ctx.actor(), now, reason=reason)}})
    await db.plans.update_many({"employee_id": ctx.user_id, "date": m["date"]}, {"$pull": {"order": mid}})
    await notify.resolve_actions(ctx.company_id, mid)
    await notify.send(ctx.company_id, m.get("dispatch_owner_id"), "urgent_declined", f"{ctx.user.name} declined: {reason}",
                      f"{m['customer_name']} is unassigned again", link={"type": "meeting", "id": mid}, tz=ctx.company.timezone)
    return {"ok": True, "meeting_id": mid}
