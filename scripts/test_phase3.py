"""
Phase 3 test suite — budgets, rate limiting, Redis, pgvector, semantic cache.

Usage:
    python scripts/test_phase3.py           # structural tests (no DB/Redis needed)
    python scripts/test_phase3.py --live    # + tests that need Postgres + Redis
"""
import asyncio
import json
import os
import pathlib
import sys
import time
import argparse

# ── Load .env ─────────────────────────────────────────────────────────────────
env = pathlib.Path(__file__).parent.parent / ".env"
for line in env.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip())

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "gateway"))

GREEN = "\033[32m"; RED = "\033[31m"; YEL = "\033[33m"; RST = "\033[0m"
PASS = f"{GREEN}PASS{RST}"; FAIL = f"{RED}FAIL{RST}"; SKIP = f"{YEL}SKIP{RST}"
results: list[bool] = []

def record(label, passed, note=""):
    print(f"  {PASS if passed else FAIL}  {label}" + (f"  ({note})" if note else ""))
    results.append(passed)

def skip(label, reason=""):
    print(f"  {SKIP}  {label}" + (f"  ({reason})" if reason else ""))


# ══════════════════════════════════════════════════════════════════════════════
# 1 + 2  Budget enforcement & token tracking — structural
# ══════════════════════════════════════════════════════════════════════════════
def test_budget_structure():
    print("\n── 1 + 2. Budget (INR) & token tracking — structure ──────────")
    import re, ast
    src_rl  = pathlib.Path("gateway/app/core/rate_limiter.py").read_text(encoding="utf-8")
    src_chat= pathlib.Path("gateway/app/api/chat.py").read_text(encoding="utf-8")
    src_cost= pathlib.Path("gateway/app/services/cost.py").read_text(encoding="utf-8")
    src_db  = pathlib.Path("gateway/app/models/db_models.py").read_text(encoding="utf-8")

    # INR budget stored in teams table
    record("teams.budget_inr column in model",
           "budget_inr" in src_db and "Numeric" in src_db)

    # Token budget stored in teams table
    record("teams.budget_tokens column in model",
           "budget_tokens" in src_db and "BigInteger" in src_db)

    # check_budget checks both INR and token limits
    record("check_budget checks token budget",
           "budget_tokens" in src_rl and "token_budget_exceeded" in src_rl)
    record("check_budget checks INR budget",
           "budget_inr" in src_rl and "inr_budget_exceeded" in src_rl)

    # Usage is recorded per request
    record("UsageRecord written per request",
           "UsageRecord" in src_chat and "db.add" in src_chat)

    # Cost computed in INR
    record("compute_cost_inr exists",
           "compute_cost_inr" in src_cost and "inr" in src_cost.lower())

    # Per-model cost table
    record("per-model INR cost table present",
           "gpt-4o-mini" in src_cost and "claude-3-haiku" in src_cost)

    # Budget checked before provider call
    lines = src_chat.splitlines()
    budget_line = next((i for i,l in enumerate(lines) if "check_budget" in l), None)
    provider_line = next((i for i,l in enumerate(lines) if "registry.route_chat" in l), None)
    record("budget checked before provider call",
           budget_line is not None and provider_line is not None and budget_line < provider_line)


# ══════════════════════════════════════════════════════════════════════════════
# 3 + 4  RPM rate limiting & HTTP 429
# ══════════════════════════════════════════════════════════════════════════════
def test_rate_limiting_structure():
    print("\n── 3 + 4. RPM rate limiting & HTTP 429 ───────────────────────")
    src_rl   = pathlib.Path("gateway/app/core/rate_limiter.py").read_text(encoding="utf-8")
    src_chat = pathlib.Path("gateway/app/api/chat.py").read_text(encoding="utf-8")

    record("sliding-window zremrangebyscore present",
           "zremrangebyscore" in src_rl)
    record("zadd + zcard for window count",
           "zadd" in src_rl and "zcard" in src_rl)
    record("rpm_limit used in check",
           "rpm_limit" in src_rl)
    record("check_rpm called in hot path",
           "check_rpm" in src_chat)
    record("HTTP 429 raised on rate limit",
           "status_code=429" in src_chat or "429" in src_chat)
    record("Retry-After header on 429",
           "Retry-After" in src_chat)
    record("X-RateLimit-Limit header on 429",
           "X-RateLimit-Limit" in src_chat)

    # 429 raised on budget exceeded too
    record("HTTP 429 raised on budget exceeded",
           "status_code=429" in src_chat and "Budget exceeded" in src_chat)


# ══════════════════════════════════════════════════════════════════════════════
# 5  Redis configuration
# ══════════════════════════════════════════════════════════════════════════════
def test_redis_config():
    print("\n── 5. Redis configuration ────────────────────────────────────")
    src_client = pathlib.Path("gateway/app/redis_client.py").read_text(encoding="utf-8")
    src_config = pathlib.Path("gateway/app/config.py").read_text(encoding="utf-8")
    src_main   = pathlib.Path("gateway/app/main.py").read_text(encoding="utf-8")
    reqs       = pathlib.Path("gateway/requirements.txt").read_text(encoding="utf-8")

    record("redis[hiredis] in requirements",   "redis" in reqs and "hiredis" in reqs)
    record("REDIS_URL in config",              "redis_url" in src_config.lower())
    record("async redis client (aioredis)",    "aioredis" in src_client or "redis.asyncio" in src_client)
    record("get_redis singleton",              "get_redis" in src_client)
    record("close_redis on shutdown",          "close_redis" in src_client and "close_redis" in src_main)
    record("Redis used for RPM window",        "rpm" in pathlib.Path("gateway/app/core/rate_limiter.py").read_text(encoding="utf-8").lower())
    record("Redis used for trace stream",      "xadd" in pathlib.Path("gateway/app/services/trace_publisher.py").read_text(encoding="utf-8"))


# ══════════════════════════════════════════════════════════════════════════════
# 6  pgvector integration
# ══════════════════════════════════════════════════════════════════════════════
def test_pgvector():
    print("\n── 6. pgvector integration ───────────────────────────────────")
    src_model  = pathlib.Path("gateway/app/models/db_models.py").read_text(encoding="utf-8")
    src_cache  = pathlib.Path("gateway/app/core/semantic_cache.py").read_text(encoding="utf-8")
    init_sql   = pathlib.Path("infra/postgres/init.sql").read_text(encoding="utf-8")
    reqs       = pathlib.Path("gateway/requirements.txt").read_text(encoding="utf-8")

    record("pgvector in requirements",             "pgvector" in reqs)
    record("CREATE EXTENSION vector in init.sql",  "CREATE EXTENSION IF NOT EXISTS vector" in init_sql)
    record("vector(1536) column in init.sql",      "vector(1536)" in init_sql)
    record("Vector(1536) in SQLAlchemy model",     "Vector(1536)" in src_model)
    record("cache_embeddings table in model",      "cache_embeddings" in src_model)
    record("ivfflat index in init.sql",            "ivfflat" in init_sql)
    record("cosine distance operator <=>",         "<=>" in src_cache)


# ══════════════════════════════════════════════════════════════════════════════
# 7  Semantic cache logic
# ══════════════════════════════════════════════════════════════════════════════
def test_semantic_cache_logic():
    print("\n── 7. Semantic cache logic ───────────────────────────────────")
    src = pathlib.Path("gateway/app/core/semantic_cache.py").read_text(encoding="utf-8")

    record("_embed() calls OpenAI embeddings API",        "embeddings.create" in src)
    record("_request_hash() for exact dedup",             "_request_hash" in src and "sha256" in src)
    record("team_id scoped lookup",                       "team_id" in src and "WHERE team_id" in src)
    record("model scoped lookup",                         "AND model" in src)
    record("TTL enforced in SQL (expires_at > now)",      "expires_at > :now" in src)
    record("similarity threshold applied",                "cache_similarity_threshold" in src)
    record("hit_count incremented on cache hit",          "hit_count = hit_count + 1" in src)
    record("tools requests NOT cached",                   "tools" in pathlib.Path("gateway/app/api/chat.py").read_text(encoding="utf-8") and "not body.tools" in pathlib.Path("gateway/app/api/chat.py").read_text(encoding="utf-8"))
    record("store() saves embedding + response",          "async def store" in src and "CacheEmbedding" in src)
    record("get_hit_rate() per team",                     "get_hit_rate" in src and "hit_count" in src)


# ══════════════════════════════════════════════════════════════════════════════
# 8  TTL and similarity threshold config
# ══════════════════════════════════════════════════════════════════════════════
def test_cache_config():
    print("\n── 8. Cache TTL & similarity threshold ───────────────────────")
    src_config = pathlib.Path("gateway/app/config.py").read_text(encoding="utf-8")
    src_cache  = pathlib.Path("gateway/app/core/semantic_cache.py").read_text(encoding="utf-8")
    dot_env    = pathlib.Path(".env").read_text(encoding="utf-8")

    record("cache_ttl_seconds in Settings",          "cache_ttl_seconds" in src_config)
    record("cache_similarity_threshold in Settings", "cache_similarity_threshold" in src_config)
    record("CACHE_TTL_SECONDS in .env",              "CACHE_TTL_SECONDS" in dot_env)
    record("CACHE_SIMILARITY_THRESHOLD in .env",     "CACHE_SIMILARITY_THRESHOLD" in dot_env)
    record("TTL used as timedelta in store()",       "timedelta" in src_cache and "ttl" in src_cache)
    record("per-request TTL override supported",
           "cache_ttl" in pathlib.Path("gateway/app/api/schemas.py").read_text(encoding="utf-8"))
    record("similarity check gate in lookup()",      "< settings.cache_similarity_threshold" in src_cache)

    # Read actual configured values
    threshold = float(os.environ.get("CACHE_SIMILARITY_THRESHOLD", "0"))
    ttl       = int(os.environ.get("CACHE_TTL_SECONDS", "0"))
    record(f"threshold={threshold} in sensible range [0.5, 1.0]", 0.5 <= threshold <= 1.0)
    record(f"TTL={ttl}s > 0",                        ttl > 0)


# ══════════════════════════════════════════════════════════════════════════════
# 9  Cache hit rate display (frontend + API)
# ══════════════════════════════════════════════════════════════════════════════
def test_hit_rate_display():
    print("\n── 9. Cache hit rate display ─────────────────────────────────")
    src_obs   = pathlib.Path("gateway/app/api/observability.py").read_text(encoding="utf-8")
    src_dash  = pathlib.Path("frontend/src/pages/Dashboard.jsx").read_text(encoding="utf-8")
    src_mock  = pathlib.Path("frontend/src/mock.js").read_text(encoding="utf-8")

    record("GET /api/cache/hit-rate endpoint",        "/cache/hit-rate" in src_obs)
    record("GET /api/cache/stats platform-wide endpoint", "/cache/stats" in src_obs)
    record("per_team breakdown in /cache/stats",      "per_team" in src_obs)
    record("hit_rate returned in stats",              "hit_rate" in src_obs)
    record("Dashboard fetches /api/cache/stats",      "/api/cache/stats" in src_dash or "cache/stats" in src_dash)
    record("CacheRing SVG component rendered",        "CacheRing" in src_dash)
    record("hit rate % shown in stat card",           "Cache Hit Rate" in src_dash)
    record("per-team cache bar in metrics table",     "cHits" in src_dash or "cache_hit" in src_dash.lower())
    record("MOCK_CACHE exported",                     "MOCK_CACHE" in src_mock)
    record("MOCK_CACHE imported in Dashboard",        "MOCK_CACHE" in src_dash)


# ══════════════════════════════════════════════════════════════════════════════
# Live: Redis sliding-window RPM test
# ══════════════════════════════════════════════════════════════════════════════
async def test_live_redis_rpm():
    print("\n── LIVE. Redis RPM sliding window ────────────────────────────")
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(redis_url, decode_responses=True)
        await r.ping()
    except Exception as e:
        skip("Redis live tests", f"cannot connect — {e}")
        return

    from app.core.rate_limiter import check_rpm

    test_key = "_phase3_test_key_"
    # Clean slate
    await r.delete(f"rpm:{test_key}")

    # With rpm_limit=3, first 3 calls must be allowed
    for i in range(3):
        allowed, count = await check_rpm(r, test_key, 3)
        record(f"call {i+1} of 3 allowed", allowed)

    # 4th call must be rejected
    allowed, count = await check_rpm(r, test_key, 3)
    record("4th call blocked (429)", not allowed)
    record("count > limit on blocked call", count > 3)

    await r.delete(f"rpm:{test_key}")
    await r.aclose()


# ══════════════════════════════════════════════════════════════════════════════
# Live: Postgres budget check
# ══════════════════════════════════════════════════════════════════════════════
async def test_live_budget():
    print("\n── LIVE. Postgres budget enforcement ─────────────────────────")
    db_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://tomato:tomatosecret@localhost:5432/tomatoai"
    )
    try:
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
        engine = create_async_engine(db_url, pool_size=1)
        Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with Session() as s:
            from sqlalchemy import text
            await s.execute(text("SELECT 1"))
    except Exception as e:
        skip("Postgres live tests", f"cannot connect — {e}")
        return

    from app.core.rate_limiter import check_budget

    # check_budget with a team that doesn't exist → False
    async with Session() as s:
        ok, reason = await check_budget(s, "00000000-0000-0000-0000-000000000000", 100)
        record("non-existent team → budget denied", not ok)
        record("reason = team_not_found", reason == "team_not_found")

    await engine.dispose()


# ══════════════════════════════════════════════════════════════════════════════
# Live: semantic cache unit functions (no embeddings needed)
# ══════════════════════════════════════════════════════════════════════════════
def test_cache_helpers():
    print("\n── LIVE-LITE. Cache helpers (no DB/embed needed) ─────────────")
    from app.core.semantic_cache import _request_hash

    msgs_a = [{"role": "user", "content": "Hello"}]
    msgs_b = [{"role": "user", "content": "Hello"}]
    msgs_c = [{"role": "user", "content": "World"}]

    h_a = _request_hash(msgs_a, "gpt-4o-mini")
    h_b = _request_hash(msgs_b, "gpt-4o-mini")
    h_c = _request_hash(msgs_c, "gpt-4o-mini")
    h_m = _request_hash(msgs_a, "gpt-4o")       # different model

    record("same messages + model → same hash",   h_a == h_b)
    record("different content → different hash",  h_a != h_c)
    record("different model → different hash",    h_a != h_m)
    record("hash is 64-char hex (sha256)",         len(h_a) == 64 and all(c in "0123456789abcdef" for c in h_a))


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
async def main(live: bool):
    test_budget_structure()
    test_rate_limiting_structure()
    test_redis_config()
    test_pgvector()
    test_semantic_cache_logic()
    test_cache_config()
    test_hit_rate_display()
    test_cache_helpers()

    if live:
        await test_live_redis_rpm()
        await test_live_budget()

    total  = len(results)
    passed = sum(results)
    print(f"\n{'─' * 60}")
    print(f"  {passed}/{total} checks passed")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true",
                        help="Run tests that require Redis + Postgres")
    args = parser.parse_args()
    asyncio.run(main(args.live))
