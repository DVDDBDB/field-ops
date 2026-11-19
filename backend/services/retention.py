"""Location retention (Phase 6, REQ-278/279): daily purge of GPS points older than the company setting, audited."""
from datetime import timedelta
from typing import Optional

from core.db import db
from core.models import Company, utcnow
from services import audit, geo
from services import tracking as tr


async def purge_company(company: Company, actor: Optional[dict] = None) -> dict:
    days = tr.settings_for(company)["location_retention_days"]
    cutoff = utcnow() - timedelta(days=days)
    flt = {"company_id": company.id, "recorded_at": {"$lt": cutoff}}
    res = await db.location_points.delete_many(flt)
    await audit.record(company.id, audit.LOCATION_PURGED, actor=actor, actor_type="user" if actor else "system",
                       target={"type": "settings", "id": "location_retention", "name": "Location data"},
                       after={"retention_days": days, "deleted_points": res.deleted_count, "cutoff": cutoff.isoformat()})
    return {"retention_days": days, "deleted_points": res.deleted_count, "cutoff": cutoff.isoformat()}


async def purge_all_daily() -> None:
    """Called every minute by the scheduler; runs once per company per local day."""
    async for doc in db.companies.find({}):
        company = Company.from_mongo(doc)
        key = f"purge:{company.id}:{geo.local_date(company.timezone, utcnow())}"
        if await db.job_markers.find_one({"_id": key}):
            continue
        await db.job_markers.insert_one({"_id": key, "at": utcnow()})
        await purge_company(company)
