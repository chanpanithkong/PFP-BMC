import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError
from urllib3.exceptions import HTTPError as StorageDown

from app.api import auth, listings, live, media, offers, staff
from app.core.config import get_settings
from app.core.database import engine
from app.core.redis import rds
from app.services.events import close_queue
from app.services.storage import storage

log = logging.getLogger("pfe")


@asynccontextmanager
async def lifespan(_: FastAPI):
    await storage.ensure()
    yield
    await close_queue()
    await rds.aclose()
    await engine.dispose()


app = FastAPI(
    title="Pet & Farm Exchange API",
    version="1.0.0",
    description="ICTBMC-PFE-SRS-2026-001",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)


@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    """Browsers always send Origin with a write, so a foreign value is a cross-site request (NFR-03)."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin.rstrip("/") not in get_settings().origins:
        return JSONResponse({"detail": "Cross-origin writes are not allowed"}, 403)
    return await call_next(request)


@app.exception_handler(RedisError)
@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(StorageDown)
async def unavailable(_: Request, exc: Exception):
    log.error("Dependency unavailable: %s", type(exc).__name__)
    return JSONResponse({"detail": "Service temporarily unavailable"}, 503)


@app.exception_handler(IntegrityError)
async def conflict(_: Request, exc: IntegrityError):
    log.warning("Integrity conflict: %s", type(exc.orig).__name__)
    return JSONResponse({"detail": "The record changed. Reload and try again."}, 409)


api = APIRouter(prefix="/api")
for module in (auth, listings, media, offers, staff, live):
    api.include_router(module.router)
app.include_router(api)


@app.get("/health", tags=["operations"])
async def health():
    """Liveness: the process answers."""
    return {"status": "ok"}


@app.get("/ready", tags=["operations"])
async def ready():
    """Readiness: every dependency answers."""

    async def database() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("select 1 from alembic_version"))

    async def bucket() -> None:
        if not await storage.ready():
            raise RuntimeError("bucket missing")

    checks = {"database": database(), "redis": rds.ping(), "storage": bucket()}
    results = await asyncio.gather(*(asyncio.wait_for(c, 5) for c in checks.values()), return_exceptions=True)
    state = {name: "down" if isinstance(r, BaseException) else "ok" for name, r in zip(checks, results)}
    ok = all(v == "ok" for v in state.values())
    return JSONResponse({"status": "ready" if ok else "not_ready", **state}, 200 if ok else 503)
