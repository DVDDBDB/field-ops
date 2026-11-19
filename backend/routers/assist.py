"""Fill with AI (report draft) + AI follow-up suggestions (Phase 5). Nothing is submitted or saved without a tap."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.db import db
from core.deps import Ctx, get_ctx
from core.models import utcnow
from routers.visits import FollowUpBody, insert_follow_up, own, validate_follow_up
from services import ai_assist, audit, crm, geo, storage, webscope
from services.people import bad

router = APIRouter(tags=["assist"])


class FillIn(BaseModel):
    notes: str = ""


@router.post("/meetings/{mid}/ai-fill")
async def ai_fill(mid: str, body: FillIn, ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "fill_ai")
    m = await crm.ensure_meeting(ctx, mid)
    own(ctx, m)
    if m.get("report"):
        raise HTTPException(status_code=409, detail="This report has been submitted and is read-only")
    voices = await db.files.find({"owner_type": "meeting", "owner_id": mid, "kind": "voice", "is_deleted": False}).sort("created_at", 1).to_list(20)
    typed = body.notes.strip()
    if not voices and not typed:
        raise bad("Record or type something first")
    transcripts = []
    try:
        for f in voices:
            text = f.get("transcript")
            if text is None:
                data, ctype = await storage.get_object(f["storage_path"])
                text = await ai_assist.transcribe(data, f.get("content_type") or ctype)
                await db.files.update_one({"_id": f["_id"]}, {"$set": {"transcript": text, "transcribed_at": utcnow()}})
            transcripts.append({"file_id": str(f["_id"]), "name": f["name"], "text": text})
        transcript = "\n".join(t["text"] for t in transcripts if t["text"])
        if not transcript and not typed:
            raise ai_assist.AssistFailed(ai_assist.FAIL)
        source = "\n".join(x for x in [f"Typed notes: {typed}" if typed else "", f"Voice transcript: {transcript}" if transcript else ""] if x)
        res = await ai_assist.fill(source, m, geo.local_date(ctx.company.timezone, utcnow()))
    except ai_assist.AssistFailed as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    if not webscope.ai_enabled(ctx.company, "follow_up_suggestions"):
        res["suggestions"] = []
    for s in res["suggestions"]:
        s["responsible"] = {"id": m["employee_id"], "name": m["employee_name"]}
    doc = {"transcript": transcript, "transcripts": transcripts, "typed": typed, **res, "at": utcnow(), "by": ctx.actor()}
    await db.meetings.update_one({"_id": m["_id"]}, {"$set": {"ai_fill": doc}})
    return out(doc)


def out(doc: Optional[dict]) -> Optional[dict]:
    if not doc:
        return None
    return {"transcript": doc.get("transcript", ""), "transcripts": doc.get("transcripts", []), "fields": doc.get("fields"),
            "warnings": doc.get("warnings", []), "suggestions": [s for s in doc.get("suggestions", []) if s["status"] == "pending"],
            "added": [s for s in doc.get("suggestions", []) if s["status"] == "added"]}


class AddIn(BaseModel):
    date: Optional[str] = None
    time: Optional[str] = None
    remarks: Optional[str] = None


async def suggestion(ctx: Ctx, mid: str, sid: str) -> tuple[dict, dict]:
    m = await crm.ensure_meeting(ctx, mid)
    own(ctx, m)
    s = next((x for x in (m.get("ai_fill") or {}).get("suggestions", []) if x["id"] == sid), None)
    if not s:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    if s["status"] != "pending":
        raise bad("This suggestion was already handled")
    return m, s


@router.post("/meetings/{mid}/ai-suggestions/{sid}/add")
async def add_suggestion(mid: str, sid: str, body: AddIn = AddIn(), ctx: Ctx = Depends(get_ctx)):
    webscope.require_ai(ctx.company, "follow_up_suggestions")
    m, s = await suggestion(ctx, mid, sid)
    fu = FollowUpBody(date=body.date or s["date"], time=body.time or s["time"], remarks=body.remarks if body.remarks is not None else s["remarks"],
                      responsible_id=m["employee_id"])
    due, rid, rname = await validate_follow_up(ctx, fu)  # Phase 3 rules
    doc = await insert_follow_up(ctx, m["customer_id"], m["customer_name"], mid, fu, due, rid, rname)
    await db.meetings.update_one({"_id": m["_id"], "ai_fill.suggestions.id": sid},
                                 {"$set": {"ai_fill.suggestions.$.status": "added", "ai_fill.suggestions.$.follow_up_id": str(doc["_id"])}})
    await audit.record(ctx.company_id, audit.AI_FOLLOW_UP_ACCEPTED, actor=ctx.actor(),
                       target={"type": "follow_up", "id": str(doc["_id"]), "name": m["customer_name"]},
                       after={"date": fu.date, "time": fu.time, "remarks": fu.remarks}, meta={"meeting_id": mid, "suggestion": s})
    return {"follow_up": crm.follow_up_out(doc, ctx.company.timezone, utcnow()),
            "ai_fill": out((await db.meetings.find_one({"_id": m["_id"]})).get("ai_fill"))}


@router.post("/meetings/{mid}/ai-suggestions/{sid}/dismiss")
async def dismiss_suggestion(mid: str, sid: str, ctx: Ctx = Depends(get_ctx)):
    m, _ = await suggestion(ctx, mid, sid)
    await db.meetings.update_one({"_id": m["_id"], "ai_fill.suggestions.id": sid}, {"$set": {"ai_fill.suggestions.$.status": "dismissed"}})
    return {"ai_fill": out((await db.meetings.find_one({"_id": m["_id"]})).get("ai_fill"))}
