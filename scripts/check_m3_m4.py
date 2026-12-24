import ast, os, re, sys

def parse_ok(path):
    try:
        ast.parse(open(path, encoding='utf-8').read())
        return True
    except Exception as e:
        print(f"    parse error in {path}: {e}")
        return False

def has(path, *patterns):
    try:
        src = open(path, encoding='utf-8').read()
        return all(re.search(p, src) is not None for p in patterns)
    except Exception as e:
        print(f"    read error {path}: {e}")
        return False

GW = 'd:/TomatoAI/gateway/app'

checks = [
    # M3 — Budgets and rate limits
    ('1. Team budgets in INR (DB schema)',
        has('d:/TomatoAI/infra/postgres/init.sql',
            'budget_inr', 'cost_inr')),

    ('2. Token usage tracking (UsageRecord)',
        parse_ok(f'{GW}/models/db_models.py') and
        has(f'{GW}/models/db_models.py',
            'class UsageRecord', 'prompt_tokens', 'completion_tokens', 'cost_inr')),

    ('3. Requests-per-minute limits (Redis sliding window)',
        parse_ok(f'{GW}/core/rate_limiter.py') and
        has(f'{GW}/core/rate_limiter.py',
            'check_rpm', 'zremrangebyscore', 'rpm_limit')),

    ('4. HTTP 429 on rate limit / budget exceeded',
        has(f'{GW}/api/chat.py',
            'status_code=429', 'Retry-After', 'Budget exceeded')),

    ('5. Redis client configured',
        parse_ok(f'{GW}/redis_client.py') and
        has(f'{GW}/redis_client.py',
            'aioredis', 'from_url', 'get_redis')),

    # M4 — Semantic cache
    ('6. pgvector in DB schema',
        has('d:/TomatoAI/infra/postgres/init.sql',
            'CREATE EXTENSION IF NOT EXISTS vector',
            'vector\\(1536\\)', 'ivfflat')),

    ('7. Embedding-based semantic cache',
        parse_ok(f'{GW}/core/semantic_cache.py') and
        has(f'{GW}/core/semantic_cache.py',
            'lookup', 'store', 'embedding', 'cosine')),

    ('8. Configurable TTL and similarity threshold',
        has(f'{GW}/core/semantic_cache.py',
            'cache_ttl', 'cache_similarity_threshold') and
        has(f'{GW}/config.py',
            'cache_similarity_threshold', 'cache_ttl_seconds')),

    ('9. Cache hit-rate metric endpoint',
        has(f'{GW}/api/observability.py',
            'hit.rate', 'hit_rate') and
        has(f'{GW}/core/semantic_cache.py',
            'get_hit_rate', 'hit_count')),
]

ok_count = 0
for label, ok in checks:
    status = 'OK  ' if ok else 'FAIL'
    print(f'  {status}  {label}')
    if ok:
        ok_count += 1

print(f'\n  {ok_count}/{len(checks)} checks passed')
sys.exit(0 if ok_count == len(checks) else 1)
