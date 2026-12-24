"""
Tomato AI Gateway — main FastAPI application.
"""
import structlog
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.redis_client import get_redis, close_redis
from app.api.chat import router as chat_router
from app.api.eval_hooks import router as eval_router
from app.api.observability import router as obs_router
from app.api.prompts import router as prompts_router
from app.api.evals import router as evals_router

logger = structlog.get_logger()


async def _wait_for_db():
    """Retry DB connection until Postgres is ready (handles cold-start race)."""
    from sqlalchemy import text
    from app.database import AsyncSessionLocal
    for attempt in range(20):
        try:
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))
            logger.info("db_ready")
            return
        except Exception as e:
            logger.warning("db_not_ready", attempt=attempt, error=str(e))
            time.sleep(2)
    raise RuntimeError("Database never became ready")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("gateway_starting", eval_mode=settings.eval_mode)
    await _wait_for_db()
    await get_redis()
    logger.info("gateway_ready")
    yield
    await close_redis()
    logger.info("gateway_stopped")


app = FastAPI(
    title="Tomato AI Gateway",
    description="OpenAI-compatible LLM gateway for 40 Tomato product teams",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logger(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    latency = int((time.monotonic() - start) * 1000)
    logger.info(
        "request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        latency_ms=latency,
    )
    return response


# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(chat_router)
app.include_router(obs_router)
app.include_router(prompts_router)
app.include_router(evals_router)
app.include_router(eval_router)   # always registered; handler returns 404 if EVAL_MODE=false


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception):
    logger.error("unhandled_error", error=str(exc), path=request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": {"message": str(exc), "type": "internal_error"}},
    )
