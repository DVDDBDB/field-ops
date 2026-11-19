"""AI customer insights (REQ-324..326): cached summary + up to 3 next actions that only act on tap."""
import hashlib
import json

from core.db import db
from core.deps import Ctx
from core.models import utcnow
from services import ai7, crm, geo

EMPTY = "Not enough history for insights yet"


async def facts(ctx: Ctx, cust: dict) -> dict:
    visits = await db.meetings.find({"customer_id": str(cust["_id"]), "status": "completed"}).sort("start_at", -1).limit(6).to_list(6)
    fus = await db.follow_ups.find({"customer_id": str(cust["_id"]), "status": {"$in": ["open", "in_progress"]}}).sort("due_at", 1).to_list(10)
    return {"customer": cust["name"], "status": cust.get("status"), "category": cust.get("category"),
            "completed_visits": await db.meetings.count_documents({"customer_id": str(cust["_id"]), "status": "completed"}),
            "last_visits": [{"date": m["date"], "by": m.get("employee_name"), "outcome": crm.OUTCOMES.get((m.get("report") or {}).get("outcome"), ""),
                             "notes": (m.get("report") or {}).get("notes", "")[:300], "requirements": (m.get("report") or {}).get("requirements", "")[:300]}
                            for m in visits],
            "open_follow_ups": [{"date": f["date"], "remarks": f.get("remarks", "")} for f in fus],
            "today": geo.local_date(ctx.company.timezone, utcnow())}


async def ref_alive(ref: dict) -> bool:
    if ref["type"] == "follow_up":
        return bool(await db.follow_ups.find_one({"_id": crm.to_oid(ref["id"]), "status": {"$in": ["open", "in_progress"]}}, {"_id": 1}))
    return bool(await db.meetings.find_one({"_id": crm.to_oid(ref["id"]), "status": {"$nin": ["cancelled"]}}, {"_id": 1}))


async def _live_applied(data: dict) -> list[str]:
    """'Added' only while the created follow-up / visit still exists."""
    refs = data.get("applied_refs") or {}
    return [aid for aid, ref in refs.items() if await ref_alive(ref)]


async def get(ctx: Ctx, cust: dict, refresh: bool = False) -> dict:
    fx = await facts(ctx, cust)
    if not fx["completed_visits"]:
        return {"empty": True, "message": EMPTY, "facts": fx}
    h = hashlib.sha1(json.dumps(fx, sort_keys=True, default=str).encode()).hexdigest()
    cid = str(cust["_id"])
    cached = await db.customer_insights.find_one({"_id": cid})
    if cached and not refresh:
        return {**cached["data"], "applied": await _live_applied(cached["data"]), "generated_at": cached["at"].isoformat(), "stale": cached["hash"] != h, "facts": fx}
    out = await ai7.json_out(
        "You are a sales assistant for an Indian field-sales team. Summarise one customer relationship from visit reports.", fx,
        'Return {"relationship_status": "Strong|Stable|At risk|New", "summary": "2-3 sentences", "requirements": ["..."], '
        '"actions": [{"type": "follow_up|visit", "title": "short action", "reason": "one line"}]} with at most 3 actions.')
    if not out:
        if cached:
            return {**cached["data"], "applied": await _live_applied(cached["data"]), "generated_at": cached["at"].isoformat(),
                    "stale": True, "facts": fx, "message": "AI assistant is unavailable right now"}
        return {"empty": False, "unavailable": True, "message": "AI assistant is unavailable right now", "facts": fx}
    acts = [{"id": str(i), "type": "visit" if a.get("type") == "visit" else "follow_up", "title": str(a.get("title", ""))[:120],
             "reason": str(a.get("reason", ""))[:200]} for i, a in enumerate((out.get("actions") or [])[:3]) if a.get("title")]
    data = {"empty": False, "relationship_status": str(out.get("relationship_status") or ""), "summary": str(out.get("summary") or ""),
            "requirements": [str(x) for x in (out.get("requirements") or [])][:5], "actions": acts}
    # keep what was already added: a refreshed action with the same title maps to the earlier created item
    old = (cached or {}).get("data") or {}
    old_titles = {a["id"]: a["title"].strip().lower() for a in old.get("actions", [])}
    refs = {}
    for a in acts:
        for oid, ref in (old.get("applied_refs") or {}).items():
            if old_titles.get(oid) == a["title"].strip().lower():
                refs[a["id"]] = ref
    data["applied_refs"] = refs
    data["applied"] = await _live_applied(data)
    now = utcnow()
    await db.customer_insights.replace_one({"_id": cid}, {"_id": cid, "company_id": ctx.company_id, "data": data, "hash": h, "at": now}, upsert=True)
    return {**data, "generated_at": now.isoformat(), "stale": False, "facts": fx}
