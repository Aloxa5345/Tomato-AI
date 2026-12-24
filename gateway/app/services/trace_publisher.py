"""
Publish trace events to Redis Streams asynchronously.
The trace_pipeline service consumes these and writes to Postgres.

This NEVER blocks the request hot path — it uses fire-and-forget asyncio.
"""
import asyncio
import json
import time
from typing import Optional
import structlog

logger = structlog.get_logger()

TRACE_STREAM = "tomato:traces"


async def publish_trace(redis, trace: dict):
    """Non-blocking trace publish. Errors are logged, not raised."""
    try:
        await redis.xadd(TRACE_STREAM, {k: json.dumps(v) if not isinstance(v, str) else v
                                         for k, v in trace.items()})
    except Exception as e:
        logger.warning("trace_publish_failed", error=str(e))


def fire_and_forget_trace(redis, trace: dict):
    """Schedule publish as a background task — does not block caller."""
    asyncio.create_task(publish_trace(redis, trace))
