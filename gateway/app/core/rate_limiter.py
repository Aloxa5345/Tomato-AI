"""
Redis-based sliding-window rate limiter (requests per minute per API key).
Budget enforcement (token + INR) uses Postgres aggregate queries.
"""
import time
from app.config import settings


async def check_rpm(redis, key_id: str, rpm_limit: int) -> tuple[bool, int]:
    """
    Sliding-window counter.
    Returns (allowed, current_count).
    """
    now = int(time.time())
    window_start = now - settings.rpm_window_seconds
    redis_key = f"rpm:{key_id}"

    pipe = redis.pipeline()
    pipe.zremrangebyscore(redis_key, "-inf", window_start)
    pipe.zadd(redis_key, {str(now) + "_" + str(id(pipe)): now})
    pipe.zcard(redis_key)
    pipe.expire(redis_key, settings.rpm_window_seconds + 5)
    results = await pipe.execute()

    current_count = results[2]
    allowed = current_count <= rpm_limit
    if not allowed:
        # Roll back the add
        await redis.zremrangebyscore(redis_key, now, now)
    return allowed, current_count


async def check_budget(db, team_id: str, estimated_tokens: int) -> tuple[bool, str]:
    """
    Check whether the team has remaining token and INR budget.
    Returns (allowed, reason).
    """
    from sqlalchemy import text
    result = await db.execute(
        text("""
            SELECT
                t.budget_tokens,
                t.budget_inr,
                COALESCE(SUM(u.total_tokens), 0) AS used_tokens,
                COALESCE(SUM(u.cost_inr), 0)     AS used_inr
            FROM teams t
            LEFT JOIN usage_records u ON u.team_id = t.id
            WHERE t.id = :team_id
            GROUP BY t.budget_tokens, t.budget_inr
        """),
        {"team_id": str(team_id)},
    )
    row = result.fetchone()
    if row is None:
        return False, "team_not_found"

    if row.budget_tokens is not None:
        remaining = row.budget_tokens - row.used_tokens
        if remaining < estimated_tokens:
            return False, f"token_budget_exceeded (remaining={remaining})"

    if row.budget_inr is not None:
        est_inr = (estimated_tokens / 1000) * settings.inr_per_1k_input_tokens
        remaining_inr = float(row.budget_inr) - float(row.used_inr)
        if remaining_inr < est_inr:
            return False, f"inr_budget_exceeded (remaining=₹{remaining_inr:.4f})"

    return True, "ok"
