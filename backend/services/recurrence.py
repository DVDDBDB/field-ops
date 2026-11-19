"""Recurring meetings: series template + occurrences generated up to 60 days ahead (extended daily)."""
from datetime import date as date_cls, timedelta

from core.db import db
from core.models import utcnow
from services import crm, geo

WINDOW_DAYS = 60
FREQ_LABEL = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly"}
WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def label(series: dict) -> str:
    base = FREQ_LABEL[series["freq"]]
    if series["freq"] == "weekly":
        base += " (" + ", ".join(WD[d] for d in series["weekdays"]) + ")"
    if series.get("until"):
        base += f" until {series['until']}"
    elif series.get("count"):
        base += f", {series['count']} times"
    return base


def dates(series: dict, start: str, horizon: str):
    first = date_cls.fromisoformat(series["start_date"])
    d = date_cls.fromisoformat(start)
    end = date_cls.fromisoformat(horizon)
    if series.get("until"):
        end = min(end, date_cls.fromisoformat(series["until"]))
    while d <= end:
        f = series["freq"]
        if (f == "daily") or (f == "weekly" and d.weekday() in series["weekdays"]) or (f == "monthly" and d.day == first.day):
            yield d.isoformat()
        d += timedelta(days=1)


async def generate(series: dict, tz: str) -> int:
    """Create missing occurrences up to today+60 days (idempotent)."""
    today = geo.local_date(tz, utcnow())
    horizon = (date_cls.fromisoformat(today) + timedelta(days=WINDOW_DAYS)).isoformat()
    start = max(series["start_date"], series.get("generated_until") or series["start_date"])
    made = series.get("generated_count", 0)
    created = 0
    last = series.get("generated_until")
    for d in dates(series, start, horizon):
        if series.get("count") and made >= series["count"]:
            break
        if d == series.get("generated_until"):
            continue
        t = series["template"]
        day0, _ = geo.day_bounds(tz, d)
        hh = geo.parse_hhmm(t["start_time"])
        st = day0 + timedelta(hours=hh.hour, minutes=hh.minute)
        now = utcnow()
        doc = {**t, "company_id": series["company_id"], "date": d, "start_at": st, "end_at": st + timedelta(minutes=t["duration_min"]),
               "status": "planned", "recurrence_id": str(series["_id"]), "repeat_label": label(series),
               "history": [crm.hist("created", f"Recurring meeting · {label(series)}", None, now)],
               "created_at": now, "updated_at": now}
        await db.meetings.insert_one(doc)
        made += 1
        created += 1
        last = d
    await db.meeting_series.update_one({"_id": series["_id"]}, {"$set": {"generated_until": last or horizon, "generated_count": made}})
    return created


async def extend_all() -> None:
    from core.models import Company
    async for c in db.companies.find({}):
        company = Company.from_mongo(c)
        async for s in db.meeting_series.find({"company_id": company.id, "active": True}):
            await generate(s, company.timezone)
