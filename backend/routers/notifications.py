"""Notification centre (bell + list)."""
from fastapi import APIRouter, Depends, HTTPException

from core.db import db
from core.deps import Ctx, get_ctx, to_oid
from core.models import utcnow
from services import notify

router = APIRouter(tags=["notifications"])


@router.get("/notifications")
async def list_notifications(limit: int = 50, ctx: Ctx = Depends(get_ctx)):
    docs = await db.notifications.find({"user_id": ctx.user_id}).sort("created_at", -1).to_list(min(max(limit, 1), 200))
    return {"items": [notify.out(n, ctx.company.timezone) for n in docs], "unread": await notify.unread(ctx.user_id)}


@router.post("/notifications/{nid}/read")
async def read_notification(nid: str, ctx: Ctx = Depends(get_ctx)):
    n = await db.notifications.find_one({"_id": to_oid(nid), "user_id": ctx.user_id})
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    if not n.get("read_at"):
        n["read_at"] = utcnow()
        await db.notifications.update_one({"_id": n["_id"]}, {"$set": {"read_at": n["read_at"]}})
    return {"notification": notify.out(n, ctx.company.timezone), "unread": await notify.unread(ctx.user_id)}


@router.post("/notifications/read-all")
async def read_all(ctx: Ctx = Depends(get_ctx)):
    await db.notifications.update_many({"user_id": ctx.user_id, "read_at": None}, {"$set": {"read_at": utcnow()}})
    return {"unread": 0}
