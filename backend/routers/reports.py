"""Phase 6 reports (JSON + PDF + Excel) — exports are rendered from the same JSON (totals match, Q-45)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from core.deps import Ctx, get_ctx
from core.models import FE, utcnow
from routers.web import filters
from services import audit, reporting, webscope

router = APIRouter(tags=["reports"])
TITLES = {"attendance": "Attendance report", "visits": "Visits report", "follow-ups": "Follow-ups report", "travel": "Travel report"}


async def build(ctx: Ctx, kind: str, d0: str, d1: str, f: dict, group_by: str) -> dict:
    if kind == "attendance":
        return await reporting.attendance(ctx, d0, d1, f)
    if kind == "visits":
        if group_by not in ("employee", "customer", "supervisor"):
            raise HTTPException(status_code=400, detail="group_by must be employee, customer or supervisor")
        return await reporting.visits(ctx, d0, d1, f, group_by)
    if kind == "follow-ups":
        return await reporting.follow_ups(ctx, d0, d1, f)
    if kind == "travel":
        return await reporting.travel(ctx, d0, d1, f)
    raise HTTPException(status_code=404, detail="Unknown report")


@router.get("/reports/{kind}")
async def report(kind: str, range: str = "week", from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None,
                 group_by: str = "employee", format: str = "json", f: dict = Depends(filters), ctx: Ctx = Depends(get_ctx)):
    if ctx.role == FE:
        raise HTTPException(status_code=403, detail="Reports are for managers")
    d0, d1 = webscope.date_range(ctx.company.timezone, range, from_, to)
    rep = await build(ctx, kind, d0, d1, f, group_by)
    title = TITLES[kind] + (f" by {group_by}" if kind == "visits" else "")
    if format == "json":
        return {"title": title, "range": {"from": d0, "to": d1}, "header": reporting.header_lines(ctx, title, d0, d1), **rep}
    if format not in ("pdf", "xlsx"):
        raise HTTPException(status_code=400, detail="format must be json, pdf or xlsx")
    data = reporting.to_pdf(ctx, title, d0, d1, rep) if format == "pdf" else reporting.to_xlsx(ctx, title, d0, d1, rep)
    await audit.record(ctx.company_id, audit.REPORT_EXPORTED, actor=ctx.actor(), target={"type": "report", "id": kind, "name": title},
                       after={"format": format, "from": d0, "to": d1, "rows": len(rep["rows"])})
    name = f"{kind}-{d0}-to-{d1}.{format}"
    mt = "application/pdf" if format == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(data, media_type=mt, headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Generated-At": utcnow().isoformat()})
