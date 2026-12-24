"""
Observability endpoints:
  GET /api/metrics          — Prometheus text format
  GET /api/traces           — paginated trace list
  GET /api/dashboard        — p50/p95 latency, error rate, spend by team
  GET /api/cache/hit-rate   — cache hit rate by team
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.circuit_breaker import get_all_states
from app.core.semantic_cache import get_hit_rate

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
