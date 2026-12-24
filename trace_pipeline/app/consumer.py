"""
Async Redis Streams consumer that persists traces to Postgres.

This runs as a separate service and NEVER blocks gateway requests.
It uses consumer groups so multiple replicas can share the load.
"""
import asyncio
import json
import os
import uuid
from datetime import datetime, timezone

import redis.asyncio as aioredis
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

logger = structlog.get_logger()

STREAM = "tomato:traces"
GROUP = "trace-consumers"
CONSUMER = f"consumer-{uuid.uuid4().hex[:8]}"

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://tomato:tomatosecret@localhost:5432/tomatoai")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

engine = create_async_engine(DATABASE_URL, pool_size=5)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def ensure_consumer_group(redis):
    try:
        await redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
        logger.info("consumer_group_created", group=GROUP)
    except Exception as e:
        if "BUSYGROUP" in str(e):
            pass  # group already exists
        else:
            logger.warning("xgroup_create_error", error=str(e))


async def process_message(db: AsyncSession, message_id: str, fields: dict):
    def _safe(key, default=None):
        v = fields.get(key)
        if v is None:
            return default
        try:
            return json.loads(v)
        except (json.JSONDecodeError, TypeError):
            return v

    team_id = _safe("team_id")
    try:
        team_uuid = uuid.UUID(team_id) if team_id else None
    except ValueError:
        team_uuid = None

    await db.execute(
        text("""
            INSERT INTO traces (
                request_id, team_id, provider, model,
                prompt_tokens, completion_tokens, cost_inr,
                latency_ms, cache_hit, fallback_used,
                routing_policy, status, error_message
            ) VALUES (
                :request_id, :team_id, :provider, :model,
                :prompt_tokens, :completion_tokens, :cost_inr,
                :latency_ms, :cache_hit, :fallback_used,
                :routing_policy, :status, :error_message
            )
        """),
        {
            "request_id": _safe("request_id", "unknown"),
            "team_id": team_uuid,
            "provider": _safe("provider"),
            "model": _safe("model"),
            "prompt_tokens": int(_safe("prompt_tokens", 0) or 0),
            "completion_tokens": int(_safe("completion_tokens", 0) or 0),
            "cost_inr": float(_safe("cost_inr", 0) or 0),
            "latency_ms": int(_safe("latency_ms", 0) or 0),
            "cache_hit": str(_safe("cache_hit", "false")).lower() == "true",
            "fallback_used": str(_safe("fallback_used", "false")).lower() == "true",
            "routing_policy": _safe("routing_policy"),
            "status": _safe("status", "success"),
            "error_message": _safe("error_message"),
        },
    )
    await db.commit()


async def consume():
    redis = aioredis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)
    await ensure_consumer_group(redis)
    logger.info("trace_consumer_started", consumer=CONSUMER)

    while True:
        try:
            messages = await redis.xreadgroup(
                GROUP, CONSUMER, {STREAM: ">"}, count=10, block=2000
            )
            if not messages:
                continue

            async with SessionLocal() as db:
                for stream_name, entries in messages:
                    for message_id, fields in entries:
                        try:
                            await process_message(db, message_id, fields)
                            await redis.xack(STREAM, GROUP, message_id)
                        except Exception as e:
                            logger.error("trace_process_error", error=str(e), message_id=message_id)

        except Exception as e:
            logger.error("consumer_error", error=str(e))
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(consume())
