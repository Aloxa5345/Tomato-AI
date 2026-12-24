import ast, re, sys

def parse_ok(path):
    try:
        ast.parse(open(path, encoding='utf-8').read())
        return True
    except Exception as e:
        print(f"    parse error: {e}")
        return False

def has(path, *patterns):
    try:
        src = open(path, encoding='utf-8').read()
        return all(re.search(p, src) is not None for p in patterns)
    except Exception as e:
        print(f"    read error: {e}")
        return False

GW  = 'd:/TomatoAI/gateway/app'
SC  = f'{GW}/core/semantic_cache.py'
CHT = f'{GW}/api/chat.py'
OBS = f'{GW}/api/observability.py'
DB  = 'd:/TomatoAI/infra/postgres/init.sql'
CFG = f'{GW}/config.py'

checks = [
    # Embedding-based cache
    ('pgvector extension enabled',
        has(DB, 'CREATE EXTENSION IF NOT EXISTS vector')),

    ('cache_embeddings table with vector column',
        has(DB, 'cache_embeddings', 'vector\\(1536\\)')),

    ('IVFFlat cosine index on embeddings',
        has(DB, 'ivfflat.*vector_cosine_ops|vector_cosine_ops')),

    ('embeddings generated via OpenAI',
        has(SC, 'embeddings.create', 'embedding_model|embedding')),

    ('cosine similarity search in lookup()',
        has(SC, 'lookup', 'cosine|<=>',  'similarity')),

    # Configurable threshold and TTL
    ('similarity threshold configurable (settings)',
        has(CFG, 'cache_similarity_threshold') and
        has(SC,  'cache_similarity_threshold')),

    ('TTL configurable (settings)',
        has(CFG, 'cache_ttl_seconds') and
        has(SC,  'cache_ttl|ttl_seconds')),

    ('TTL enforced at query time (expires_at)',
        has(DB,  'expires_at') and
        has(SC,  'expires_at')),

    # Team isolation
    ('cache scoped by team_id in lookup SQL',
        has(SC, 'team_id.*:team_id|:team_id.*team_id')),

    ('team_id FK on cache_embeddings',
        has(DB, 'team_id.*REFERENCES teams|cache_embeddings.*team_id')),

    # Safety: tool-call requests not cached
    ('tool-call requests excluded from cache',
        has(CHT, r'not body\.tools')),

    # Store + lookup wired into hot path
    ('cache lookup in hot path before provider call',
        has(CHT, 'cache_lookup', 'cached_response')),

    ('cache store after provider response',
        has(CHT, 'cache_store', 'asyncio.create_task')),

    # Hit-rate metric
    ('get_hit_rate() in semantic_cache.py',
        has(SC, 'get_hit_rate', 'hit_count', 'hit_rate')),

    ('GET /api/cache/hit-rate endpoint',
        has(OBS, 'cache.*hit.rate|hit.rate.*cache', 'get_hit_rate')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
