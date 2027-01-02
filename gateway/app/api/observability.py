"""
Observability endpoints:
  GET /api/health           — health check
  GET /api/providers/status — circuit breaker states
  GET /api/traces           — paginated trace list
  GET /api/dashboard        — p50/p95 latency, error rate, spend by team
  GET /api/cache/hit-rate   — cache hit rate by team
  GET /api/cache/stats      — platform-wide cache stats
  GET /api/stream           — SSE live trace stream (reads from Redis Stream)
"""
import asyncio
import json
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core import circuit_breaker
from app.core.circuit_breaker import get_all_states
from app.core.semantic_cache import get_hit_rate
from app.redis_client import get_redis

router = APIRouter(prefix="/api", tags=["observability"])


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/providers/status")
async def provider_status():
    """
    Returns circuit breaker state for every registered provider.
    Used by the dashboard and by chaos tests to verify fallback worked.
    """
    from app.providers import get_registry
    registry = get_registry()
    states = circuit_breaker.get_all_states()
    return {
        "circuit_breakers": states,
        "providers": registry.names(),
    }


@router.post("/providers/{name}/reset")
async def reset_circuit_breaker(name: str):
    """Force-close a circuit breaker (useful after chaos tests)."""
    await circuit_breaker.reset(name)
    return {"message": f"Circuit breaker for '{name}' reset to closed"}


@router.get("/traces")
async def get_traces(
    team_id: str = Query(default=None),
    limit: int = Query(default=50, le=500),
    offset: int = Query(default=0),
    db: AsyncSession = Depends(get_db),
):
    filters = ""
    params: dict = {"limit": limit, "offset": offset}
    if team_id:
        filters = "WHERE team_id = :team_id"
        params["team_id"] = team_id

    result = await db.execute(
        text(f"""
            SELECT id, request_id, team_id, provider, model,
                   prompt_tokens, completion_tokens, cost_inr,
                   latency_ms, cache_hit, fallback_used,
                   routing_policy, status, error_message, created_at
            FROM traces
            {filters}
            ORDER BY created_at DESC
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    rows = result.mappings().all()
    return {"traces": [dict(r) for r in rows], "count": len(rows)}


@router.get("/dashboard")
async def dashboard(db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("""
        SELECT
            t.name AS team_name,
            COUNT(tr.id) AS total_requests,
            SUM(CASE WHEN tr.status = 'error' THEN 1 ELSE 0 END) AS errors,
            ROUND(100.0 * SUM(CASE WHEN tr.status = 'error' THEN 1 ELSE 0 END)
                  / NULLIF(COUNT(tr.id), 0), 2) AS error_rate_pct,
            PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY tr.latency_ms) AS p50_latency_ms,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY tr.latency_ms) AS p95_latency_ms,
            COALESCE(SUM(tr.cost_inr), 0) AS total_spend_inr
        FROM teams t
        LEFT JOIN traces tr ON tr.team_id = t.id
        GROUP BY t.id, t.name
        ORDER BY total_spend_inr DESC
    """))
    rows = result.mappings().all()
    return {"dashboard": [dict(r) for r in rows]}


@router.get("/cache/hit-rate")
async def cache_hit_rate(
    team_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    rate = await get_hit_rate(db, team_id)
    return rate


@router.get("/cache/stats")
async def cache_stats_all(db: AsyncSession = Depends(get_db)):
    """Platform-wide cache stats: total entries, hits, hit rate, and per-team breakdown."""
    result = await db.execute(text("""
        SELECT
            t.id::text        AS team_id,
            t.name            AS team_name,
            COUNT(c.id)       AS total_entries,
            COALESCE(SUM(c.hit_count), 0) AS total_hits,
            ROUND(
                COALESCE(SUM(c.hit_count), 0)::numeric
                / NULLIF(COUNT(c.id), 1), 4
            )                 AS hit_rate,
            MIN(c.expires_at) AS earliest_expiry,
            MAX(c.expires_at) AS latest_expiry
        FROM teams t
        LEFT JOIN cache_embeddings c ON c.team_id = t.id
        GROUP BY t.id, t.name
        ORDER BY total_hits DESC
    """))
    rows = result.mappings().all()
    per_team = [dict(r) for r in rows]

    total_entries = sum(r["total_entries"] for r in per_team)
    total_hits    = sum(r["total_hits"]    for r in per_team)
    platform_rate = round(total_hits / total_entries, 4) if total_entries else 0.0

    return {
        "platform": {
            "total_entries": total_entries,
            "total_hits":    total_hits,
            "hit_rate":      platform_rate,
            "similarity_threshold": None,
        },
        "per_team": per_team,
    }


# ── SSE live trace stream ─────────────────────────────────────────────────────

TRACE_STREAM   = "tomato:traces"
SSE_GROUP      = "sse-readers"
SSE_BATCH      = 20    # max messages per read
SSE_BLOCK_MS   = 2000  # block up to 2 s waiting for new messages
SSE_HEARTBEAT  = 15    # send a keepalive comment every N seconds


@router.get("/stream")
async def trace_stream():
    """
    Server-Sent Events endpoint.  Each event is a JSON-encoded trace object.
    The client receives new traces within ~2 s of them hitting Redis.
    A comment heartbeat is sent every 15 s to keep the connection alive through
    proxies and Cloudflare Workers.
    """
    redis = await get_redis()

    # Create the consumer group if it doesn't exist yet
    try:
        await redis.xgroup_create(TRACE_STREAM, SSE_GROUP, id="$", mkstream=True)
    except Exception as e:
        if "BUSYGROUP" not in str(e):
            pass  # already exists — that's fine

    import uuid
    consumer_id = f"sse-{uuid.uuid4().hex[:8]}"

    async def event_generator():
        last_heartbeat = asyncio.get_event_loop().time()
        try:
            while True:
                now = asyncio.get_event_loop().time()

                # Heartbeat comment so the connection doesn't idle-timeout
                if now - last_heartbeat >= SSE_HEARTBEAT:
                    yield ": keepalive\n\n"
                    last_heartbeat = now

                try:
                    messages = await redis.xreadgroup(
                        SSE_GROUP, consumer_id,
                        {TRACE_STREAM: ">"},
                        count=SSE_BATCH,
                        block=SSE_BLOCK_MS,
                    )
                except Exception:
                    await asyncio.sleep(1)
                    continue

                if not messages:
                    continue

                for _stream, entries in messages:
                    for msg_id, fields in entries:
                        # Ack immediately — SSE is best-effort, not transactional
                        try:
                            await redis.xack(TRACE_STREAM, SSE_GROUP, msg_id)
                        except Exception:
                            pass

                        # Decode field values (all stored as strings)
                        def _v(key, default=None):
                            val = fields.get(key, default)
                            if val is None:
                                return default
                            try:
                                return json.loads(val)
                            except Exception:
                                return val

                        event_data = {
                            "request_id":        _v("request_id"),
                            "team_id":           _v("team_id"),
                            "provider":          _v("provider"),
                            "model":             _v("model"),
                            "prompt_tokens":     int(_v("prompt_tokens", 0) or 0),
                            "completion_tokens": int(_v("completion_tokens", 0) or 0),
                            "cost_inr":          float(_v("cost_inr", 0) or 0),
                            "latency_ms":        int(_v("latency_ms", 0) or 0),
                            "cache_hit":         str(_v("cache_hit", "false")).lower() == "true",
                            "fallback_used":     str(_v("fallback_used", "false")).lower() == "true",
                            "routing_policy":    _v("routing_policy"),
                            "status":            _v("status", "success"),
                        }
                        yield f"data: {json.dumps(event_data)}\n\n"

        except asyncio.CancelledError:
            pass   # client disconnected

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # disable nginx buffering
        },
    )
