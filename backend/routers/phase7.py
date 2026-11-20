"""Phase 7 API: push tokens, notification preferences, alerts, summaries, assistant, prediction,
analytics, customer insights and documented test triggers."""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx, require_roles
from core.models import ADMIN, FE, SA, utcnow
from services import (alerts, analytics, assistant, audit, channels, crm, geo, insights, notify, predict, reporting,
                      summaries, webscope)
from services.people import bad
from services.visibility import ensure_visible

router = APIRouter(tags=["phase7"])


# ---------------- Push tokens (REQ-283) ----------------
class TokenIn(BaseModel):
    token: str
    platform: Optional[str] = None


@router.post("/push/tokens")
async def register_token(body: TokenIn, ctx: Ctx = Depends(get_ctx)):
    if not body.token.strip():
        raise bad("Missing push token")
    await db.push_tokens.update_one({"token": body.token}, {"$set": {"token": body.token, "user_id": ctx.user_id, "company_id": ctx.company_id,
                                                                     "sid": ctx.sid, "platform": body.platform, "updated_at": utcnow()}}, upsert=True)
    return {"ok": True, "registered": True}


@router.delete("/push/tokens")
async def remove_token(token: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    flt = {"user_id": ctx.user_id, **({"token": token} if token else {"sid": ctx.sid})}
    res = await db.push_tokens.delete_many(flt)
    return {"ok": True, "removed": res.deleted_count}


@router.get("/push/tokens")
async def my_tokens(ctx: Ctx = Depends(get_ctx)):
    docs = await db.push_tokens.find({"user_id": ctx.user_id}).to_list(20)
    return {"items": [{"token": d["token"], "platform": d.get("platform"), "updated_at": d["updated_at"].isoformat()} for d in docs]}


# ---------------- Preferences (REQ-284/285/289) ----------------
class PrefsIn(BaseModel):
    categories: dict[str, dict[str, bool]]


@router.get("/me/notification-prefs")
async def get_prefs(ctx: Ctx = Depends(get_ctx)):
    return channels.prefs_out(await db.users.find_one({"_id": crm.to_oid(ctx.user_id)}))


@router.put("/me/notification-prefs")
async def put_prefs(body: PrefsIn, ctx: Ctx = Depends(get_ctx)):
    user = await db.users.find_one({"_id": crm.to_oid(ctx.user_id)})
    cur = channels.prefs_for(user)
    for cat, ch in body.categories.items():
        if cat not in channels.CATEGORIES:
            raise bad(f"Unknown category: {cat}")
        for k, v in ch.items():
            if k not in ("push", "email", "whatsapp"):
                raise bad("In-app notifications are always on; choose push, email or WhatsApp")
            if k == "whatsapp" and cat not in channels.WHATSAPP_CATEGORIES:
                raise bad("WhatsApp is available for Urgent, Follow-ups, Alerts and Summaries")
            cur[cat][k] = bool(v)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"notification_prefs": cur}})
    user["notification_prefs"] = cur
    return channels.prefs_out(user)


@router.get("/email/unsubscribe", response_class=HTMLResponse, include_in_schema=True)
async def unsubscribe(t: str):
    ok = channels.verify_unsubscribe(t)
    if not ok:
        return HTMLResponse(_page("This unsubscribe link is invalid or expired."), status_code=400)
    uid, cat = ok
    user = await db.users.find_one({"_id": crm.to_oid(uid)})
    if not user:
        return HTMLResponse(_page("This unsubscribe link is invalid or expired."), status_code=400)
    p = channels.prefs_for(user)
    p[cat]["email"] = False
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"notification_prefs": p}})
    return HTMLResponse(_page(f"You won't get emails for {channels.CATEGORIES[cat]} any more. You can turn them back on in the app under "
                              "Profile → Notifications."))


def _page(msg: str) -> str:
    from html import escape
    return (f'<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>FieldPilot AI</title></head>'
            f'<body style="font-family:Arial,sans-serif;background:#F3F4F6;padding:32px"><div style="max-width:480px;margin:auto;background:#fff;'
            f'padding:24px;border-radius:8px"><h2 style="margin-top:0">FieldPilot AI</h2><p>{escape(msg)}</p></div></body></html>')


# ---------------- Alerts (REQ-296..302) ----------------
async def _alert_ids(ctx: Ctx) -> list[str]:
    if ctx.role == FE:
        return [ctx.user_id]
    return [str(p["_id"]) for p in await webscope.people(ctx)] + [ctx.user_id]


@router.get("/alerts")
async def list_alerts(status: Optional[str] = None, limit: int = Query(100, le=300), ctx: Ctx = Depends(get_ctx)):
    flt: dict = {"company_id": ctx.company_id, "is_alert": True, "user_id": {"$in": await _alert_ids(ctx)}}
    if status:
        flt["status"] = status
    docs = await db.exceptions.find(flt).sort("created_at", -1).limit(limit).to_list(limit)
    counts = {s: await db.exceptions.count_documents({**{k: v for k, v in flt.items() if k != "status"}, "status": s})
              for s in ("open", "acknowledged", "resolved")}
    return {"items": [alerts.alert_out(e, ctx.company.timezone) for e in docs], "counts": counts}


async def _alert(ctx: Ctx, aid: str) -> dict:
    e = await db.exceptions.find_one({"_id": crm.to_oid(aid), "company_id": ctx.company_id})
    if not e:
        raise HTTPException(status_code=404, detail="Alert not found")
    notified = {t["id"] for step in e.get("escalations", []) for t in step["to"]}
    if e["user_id"] not in await _alert_ids(ctx) and ctx.user_id not in notified:
        raise HTTPException(status_code=403, detail="This alert is outside your team")
    return e


@router.get("/alerts/{aid}")
async def get_alert(aid: str, ctx: Ctx = Depends(get_ctx)):
    return alerts.alert_out(await _alert(ctx, aid), ctx.company.timezone)


class NoteIn(BaseModel):
    note: str = ""


async def _act(ctx: Ctx, aid: str, note: str, status: str) -> dict:
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Only managers can acknowledge or resolve alerts")
    e = await _alert(ctx, aid)
    if e["status"] == "resolved":
        raise bad("This alert is already resolved")
    if status == "acknowledged" and e["status"] == "acknowledged":
        raise bad("This alert is already acknowledged")
    act = {"by": ctx.actor(), "at": utcnow(), "note": note.strip()}
    field = "acknowledged" if status == "acknowledged" else "resolution"
    await db.exceptions.update_one({"_id": e["_id"]}, {"$set": {"status": status, field: act, "updated_at": utcnow(),
                                                               **({"resolved_at": utcnow()} if status == "resolved" else {})}})
    await audit.record(ctx.company_id, audit.ALERT_ACKNOWLEDGED if status == "acknowledged" else audit.ALERT_RESOLVED, actor=ctx.actor(),
                       target={"type": "alert", "id": aid, "name": f"{e['label']} — {e['user_name']}"},
                       before={"status": e["status"]}, after={"status": status, "note": act["note"]})
    return alerts.alert_out(await db.exceptions.find_one({"_id": e["_id"]}), ctx.company.timezone)


@router.post("/alerts/{aid}/acknowledge")
async def acknowledge(aid: str, body: NoteIn, ctx: Ctx = Depends(get_ctx)):
    return await _act(ctx, aid, body.note, "acknowledged")


@router.post("/alerts/{aid}/resolve")
async def resolve(aid: str, body: NoteIn, ctx: Ctx = Depends(get_ctx)):
    return await _act(ctx, aid, body.note, "resolved")


# ---------------- Summaries (REQ-308) ----------------
@router.get("/summaries")
async def list_summaries(kind: Optional[str] = None, limit: int = Query(60, le=200), ctx: Ctx = Depends(get_ctx)):
    flt = {"user_id": ctx.user_id, **({"kind": kind} if kind else {})}
    docs = await db.summaries.find(flt).sort("created_at", -1).limit(limit).to_list(limit)
    return {"items": [summaries.summary_out(s, ctx.company.timezone) for s in docs]}


@router.get("/summaries/{sid_}")
async def get_summary(sid_: str, ctx: Ctx = Depends(get_ctx)):
    s = await db.summaries.find_one({"_id": crm.to_oid(sid_), "user_id": ctx.user_id})
    if not s:
        raise HTTPException(status_code=404, detail="Summary not found")
    return summaries.summary_out(s, ctx.company.timezone, full=True)


# ---------------- Supervisor Assistant (REQ-310..314) ----------------
@router.get("/assistant/needs-attention")
async def needs_attention(ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Needs attention is for managers")
    webscope.require_ai(ctx.company, "assistant")
    return await assistant.needs_attention(ctx)


class RemindIn(BaseModel):
    employee_id: str
    item_id: Optional[str] = None
    message: Optional[str] = None


@router.post("/assistant/remind")
async def remind(body: RemindIn, ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Only managers can remind employees")
    emp = await ensure_visible(ctx, body.employee_id)
    text = (body.message or "").strip()[:200]
    item = next((i for i in await assistant.detect(ctx) if i["id"] == body.item_id), None) if body.item_id else None
    if not text and item:
        text = item["title"]
    title = f"Reminder from {ctx.user.name}" + (f": {text}" if text else "")
    link = item["link"] if item and item["link"]["type"] in ("meeting", "follow_up", "plan") else \
        {"type": "plan", "id": emp.id, "date": geo.local_date(ctx.company.timezone, utcnow())}
    await notify.send(ctx.company_id, emp.id, "nudge", title, "", link=link, tz=ctx.company.timezone)
    await audit.record(ctx.company_id, audit.EMPLOYEE_REMINDED, actor=ctx.actor(), target=audit.user_ref(emp),
                       after={"item": body.item_id, "message": text})
    return {"ok": True, "message": f"Reminder sent to {emp.name}"}


# ---------------- Predictive (REQ-315..319) ----------------
@router.get("/plans/{employee_id}/{d}/prediction")
async def prediction(employee_id: str, d: str, ctx: Ctx = Depends(get_ctx)):
    emp = await ensure_visible(ctx, employee_id)
    if not webscope.ai_enabled(ctx.company, "predictive"):
        return {"available": False, "hidden": True, "message": webscope.AI_OFF}
    today = geo.local_date(ctx.company.timezone, utcnow())
    if d not in ("today", today):
        return {"available": False, "message": "Predictions are for today's plan only"}
    user = await db.users.find_one({"_id": crm.to_oid(emp.id)})
    return await predict.predict_employee(ctx.company, user)


# ---------------- Analytics (REQ-320..323) ----------------
def _filters(region_id, branch_id, department_id, supervisor_id, employee_id) -> dict:
    return {"region_id": region_id, "branch_id": branch_id, "department_id": department_id, "supervisor_id": supervisor_id, "employee_id": employee_id}


@router.get("/analytics")
async def get_analytics(range: str = "month", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                        region_id: Optional[str] = None, branch_id: Optional[str] = None, department_id: Optional[str] = None,
                        supervisor_id: Optional[str] = None, employee_id: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Analytics is for managers")
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    return await analytics.compute(ctx, d0, d1, _filters(region_id, branch_id, department_id, supervisor_id, employee_id))


@router.get("/analytics/insights")
async def analytics_insights(range: str = "month", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                             region_id: Optional[str] = None, branch_id: Optional[str] = None, department_id: Optional[str] = None,
                             supervisor_id: Optional[str] = None, employee_id: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Analytics is for managers")
    webscope.require_ai(ctx.company, "analytics_insights")
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    data = await analytics.compute(ctx, d0, d1, _filters(region_id, branch_id, department_id, supervisor_id, employee_id))
    return await analytics.insights(ctx, data)


@router.get("/analytics/export")
async def analytics_export(format: str = "xlsx", range: str = "month", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                           region_id: Optional[str] = None, branch_id: Optional[str] = None, department_id: Optional[str] = None,
                           supervisor_id: Optional[str] = None, employee_id: Optional[str] = None, ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Analytics is for managers")
    if format not in ("xlsx", "pdf"):
        raise bad("Format must be pdf or xlsx")
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    rep = analytics.export_rep(await analytics.compute(ctx, d0, d1, _filters(region_id, branch_id, department_id, supervisor_id, employee_id)))
    if format == "pdf":
        return Response(reporting.to_pdf(ctx, "Analytics", d0, d1, rep), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="analytics_{d0}_{d1}.pdf"'})
    return Response(reporting.to_xlsx(ctx, "Analytics", d0, d1, rep),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="analytics_{d0}_{d1}.xlsx"'})


@router.get("/analytics/me")
async def performance_card(range: str = "week", ctx: Ctx = Depends(get_ctx)):
    """REQ-323: My performance (field employee, own stats) / Team performance (managers, scope)."""
    d0, d1 = webscope.date_range(ctx.company.timezone, range)
    f = _filters(None, None, None, None, ctx.user_id if ctx.role == FE else None)
    data = await analytics.compute(ctx, d0, d1, f)
    t = data["totals"]
    return {"kind": "my" if ctx.role == FE else "team", "title": "My performance" if ctx.role == FE else "Team performance",
            "from": d0, "to": d1, "range": range, "people": len(data["per_employee"]),
            "planned": t["planned"], "due": t["due"], "completed": t["completed"], "missed": t["missed"], "completion_rate": t["completion_rate"],
            "km": t["km"], "km_per_completed_visit": t["km_per_completed_visit"], "avg_site_minutes": t["avg_site_minutes"],
            "trend": data["completion_trend"][-7:]}


# ---------------- Customer insights (REQ-324..326) ----------------
@router.get("/customers/{cid}/insights")
async def customer_insights(cid: str, ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "customer_insights")
    return await insights.get(ctx, await crm.ensure_customer(ctx, cid))


@router.post("/customers/{cid}/insights/refresh")
async def refresh_insights(cid: str, ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "customer_insights")
    return await insights.get(ctx, await crm.ensure_customer(ctx, cid), refresh=True)


class ApplyIn(BaseModel):
    date: Optional[str] = None
    time: Optional[str] = None


@router.post("/customers/{cid}/insights/actions/{aid}/apply")
async def apply_action(cid: str, aid: str, body: ApplyIn, ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "customer_insights")
    cust = await crm.ensure_customer(ctx, cid)
    cached = await db.customer_insights.find_one({"_id": cid})
    act = next((a for a in ((cached or {}).get("data") or {}).get("actions", []) if a["id"] == aid), None)
    if not act:
        raise HTTPException(status_code=404, detail="This recommendation is no longer available. Refresh the insights.")
    prev = ((cached.get("data") or {}).get("applied_refs") or {}).get(aid)
    if prev and await insights.ref_alive(prev):
        raise bad("Already added — open it from the customer's follow-ups or meetings", 409)
    tz = ctx.company.timezone
    tomorrow = (datetime.fromisoformat(geo.local_date(tz, utcnow())) + timedelta(days=1)).date().isoformat()
    d, t = body.date or tomorrow, body.time or "10:00"
    from routers import visits as V
    if act["type"] == "follow_up":
        created = await V.create_follow_up(V.FollowUpIn(customer_id=cid, date=d, time=t, remarks=act["title"]), ctx)
        ref = {"type": "follow_up", "id": created["id"]}
    else:
        site = next((s for s in cust.get("sites", []) if s.get("lat") is not None), None) or (cust.get("sites") or [None])[0]
        if not site:
            raise bad("Add a site for this customer first")
        emp = None if ctx.role == FE else cust.get("assigned_employee_id")
        res = await V.create_meeting(V.MeetingIn(customer_id=cid, site_id=site["id"], date=d, start_time=t, duration_min=30,
                                                 purpose=act["title"], employee_id=emp, confirm_overlap=True), ctx)
        m = res.get("meeting", res) if isinstance(res, dict) else res
        ref = {"type": "meeting", "id": m["id"]}
    await db.customer_insights.update_one({"_id": cid}, {"$addToSet": {"data.applied": aid}, "$set": {f"data.applied_refs.{aid}": ref}})
    await audit.record(ctx.company_id, audit.AI_CUSTOMER_ACTION, actor=ctx.actor(), target={"type": "customer", "id": cid, "name": cust["name"]},
                       after={"action": act["title"], "type": act["type"], "created": ref})
    return {"ok": True, "created": ref, "message": "Follow-up created" if act["type"] == "follow_up" else "Visit scheduled"}


# ---------------- Test triggers (documented in test_credentials.md) ----------------
class JobIn(BaseModel):
    job: str  # alerts | escalation | daily | briefing | weekly | predictive
    date: Optional[str] = None  # daily/briefing: day; weekly: the Monday


@router.post("/admin/test/run-job")
async def run_job(body: JobIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    c = ctx.company
    today = geo.local_date(c.timezone, utcnow())
    if body.job == "alerts":
        return await alerts.run_company(c)
    if body.job == "escalation":
        return {"escalated": await alerts.escalate_company(c)}
    if body.job == "daily":
        return {"created": await summaries.daily_for(c, body.date or today)}
    if body.job == "briefing":
        return {"created": await summaries.briefing_for(c, body.date or today)}
    if body.job == "weekly":
        d = datetime.fromisoformat(body.date or today).date()
        monday = (d - timedelta(days=d.weekday())).isoformat()
        return {"created": await summaries.weekly_for(c, monday)}
    if body.job == "predictive":
        uids = [str(u["_id"]) async for u in db.users.find({"company_id": c.id}, {"_id": 1})]
        await db.predict_state.delete_many({"_id": {"$in": uids}})
        return {"employees": await predict.run_company(c)}
    raise bad("Unknown job")


class ModeIn(BaseModel):
    mode: str  # capture | expo


@router.post("/admin/test/push-mode")
async def push_mode(body: ModeIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    if body.mode not in ("capture", "expo"):
        raise bad("Mode must be capture or expo")
    await channels.set_push_sender(ctx.company_id, body.mode)
    return {"mode": await channels.push_mode(ctx.company_id), "scope": "this company only"}


@router.get("/admin/test/push-outbox")
async def push_outbox(user_id: Optional[str] = None, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    tokens = [t["token"] async for t in db.push_tokens.find({"user_id": user_id, "company_id": ctx.company_id})] if user_id else None
    flt: dict = {"company_id": ctx.company_id}
    if user_id:
        nids = [str(n["_id"]) async for n in db.notifications.find({"user_id": user_id}, {"_id": 1}).sort("created_at", -1).limit(200)]
        flt["data.notification_id"] = {"$in": nids}
    docs = await db.push_outbox.find(flt).sort("at", -1).limit(50).to_list(50)
    return {"mode": await channels.push_mode(ctx.company_id), "tokens": tokens,
            "items": [{"to": d["to"], "title": d["title"], "body": d.get("body"), "data": d.get("data"), "result": d["result"],
                       "at": d["at"].isoformat()} for d in docs]}


@router.get("/admin/test/deliveries/{nid}")
async def deliveries(nid: str, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    if not await db.notifications.find_one({"_id": crm.to_oid(nid), "company_id": ctx.company_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"items": [{"channel": d["channel"], "status": d["status"]} async for d in db.deliveries.find({"notification_id": nid})]}


class FakeIn(BaseModel):
    enabled: bool
    kmh: float = 20


@router.post("/admin/test/fake-routes")
async def fake_routes(body: FakeIn, ctx: Ctx = Depends(require_roles(SA, ADMIN))):
    await db.test_modes.update_one({"_id": ctx.company_id}, {"$set": {"fake_kmh": body.kmh if body.enabled else None}}, upsert=True)
    return {"enabled": body.enabled, "note": "Test-only straight-line matrix for this company's predictive alerts; plans and other tenants are unaffected"}
