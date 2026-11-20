import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from fastapi import APIRouter, FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402

from core.db import client, ensure_indexes  # noqa: E402
from routers import hr as hr_router
from routers import askai as askai_router
from routers import integrations as integrations_router
from routers import admin, assist, auth, crm, dispatch, imports, notifications, org, phase7, plans, reports, structure, tracking, users, visits, web  # noqa: E402
from services import alerts, predict, reminders, retention, summaries  # noqa: E402
from services.recurrence import extend_all  # noqa: E402
from seed_crm import seed_crm, seed_plans  # noqa: E402
from services.crm import mark_missed_all  # noqa: E402
from services.storage import init_storage  # noqa: E402
from seed import seed_demo  # noqa: E402
from seed_tracking import seed_tracking  # noqa: E402
from services.tracking import evaluate_all  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

app = FastAPI(
    title="FieldPilot AI API",
    version="phase-7",
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url=None,
)

api = APIRouter(prefix="/api")


@api.get("/health")
async def health():
    return {"ok": True}


api.include_router(askai_router.router)
api.include_router(integrations_router.router)
api.include_router(hr_router.router)  # before reports: /reports/expenses must win over /reports/{kind}
api.include_router(auth.router)
api.include_router(users.router)
api.include_router(org.router)
api.include_router(admin.router)
api.include_router(tracking.router)
api.include_router(crm.router)
api.include_router(visits.router)
api.include_router(plans.router)
api.include_router(notifications.router)
api.include_router(dispatch.router)
api.include_router(assist.router)
api.include_router(structure.router)
api.include_router(web.router)
api.include_router(reports.router)
api.include_router(imports.router)
api.include_router(phase7.router)
app.include_router(api)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first = errors[0] if errors else {}
    field = ".".join(str(p) for p in first.get("loc", [])[1:])
    msg = first.get("msg", "Invalid request")
    return JSONResponse(status_code=422, content={"detail": f"{field}: {msg}" if field else msg})


app.add_middleware(
    CORSMiddleware,
    allow_credentials=False,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    await ensure_indexes()
    await seed_demo()
    await seed_tracking()
    await seed_crm()
    await seed_plans()
    from seed_phase8 import seed_phase8
    await seed_phase8()
    try:
        await asyncio.to_thread(init_storage)
    except Exception as exc:
        logging.getLogger("storage").error("Storage init failed: %s", exc)
    app.state.jobs = asyncio.create_task(background_jobs())


async def background_jobs():
    """Every minute: evaluate tracking exceptions; refresh daily sample routes."""
    log = logging.getLogger("jobs")
    while True:
        await asyncio.sleep(60)
        try:
            await evaluate_all()
            await seed_tracking()
            await mark_missed_all()
            await seed_crm()
            await seed_plans()
            from seed_phase8 import seed_phase8
            await seed_phase8()
            await extend_all()
            await plans.end_of_day_all()
            await reminders.run_all()
            await retention.purge_all_daily()
            await alerts.run_all()
            await summaries.run_all()
            await predict.run_all()
            from services import integrations as _int
            await _int.sync_all()
        except Exception as exc:  # keep the loop alive
            log.exception("background job failed: %s", exc)


@app.on_event("shutdown")
async def shutdown():
    client.close()
