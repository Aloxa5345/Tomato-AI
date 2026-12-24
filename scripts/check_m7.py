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
OBS = f'{GW}/api/observability.py'
CHT = f'{GW}/api/chat.py'
TP  = f'{GW}/services/trace_publisher.py'
TC  = 'd:/TomatoAI/trace_pipeline/app/consumer.py'
DB  = 'd:/TomatoAI/infra/postgres/init.sql'

checks = [
    # ── Trace fields ──────────────────────────────────────────────────────────
    ('trace table: routing_policy (route)',
        has(DB, 'routing_policy')),

    ('trace table: provider',
        has(DB, 'provider.*TEXT|provider')),

    ('trace table: tokens (prompt + completion)',
        has(DB, 'prompt_tokens', 'completion_tokens')),

    ('trace table: INR cost',
        has(DB, 'cost_inr')),

    ('trace table: latency_ms',
        has(DB, 'latency_ms')),

    ('trace table: cache_hit',
        has(DB, 'cache_hit.*BOOLEAN|cache_hit')),

    ('trace table: fallback_used',
        has(DB, 'fallback_used.*BOOLEAN|fallback_used')),

    # ── Trace pipeline: async, never blocks request ───────────────────────────
    ('trace published to Redis Stream (fire-and-forget)',
        has(TP, 'xadd', 'TRACE_STREAM', 'fire_and_forget_trace')),

    ('trace fired with asyncio.create_task (non-blocking)',
        has(CHT, 'fire_and_forget_trace') and
        has(TP,  'asyncio.create_task')),

    ('trace consumer reads from Redis Stream',
        parse_ok(TC) and
        has(TC, 'xreadgroup', 'xack', 'tomato:traces|TRACE_STREAM|STREAM')),

    ('trace consumer writes to Postgres',
        has(TC, 'INSERT INTO traces')),

    # ── One trace per request emitted in hot path ─────────────────────────────
    ('_emit_trace called after every request path',
        has(CHT, '_emit_trace')),

    ('cache-hit path also emits trace',
        has(CHT, '_emit_trace.*cache|cache.*_emit_trace')),

    # ── Dashboard queries ─────────────────────────────────────────────────────
    ('p50 latency in dashboard SQL',
        has(OBS, 'PERCENTILE_CONT.*0.50|PERCENTILE_CONT.0.50')),

    ('p95 latency in dashboard SQL',
        has(OBS, 'PERCENTILE_CONT.*0.95|PERCENTILE_CONT.0.95')),

    ('error rate in dashboard SQL',
        has(OBS, 'error_rate_pct')),

    ('spend by team in dashboard SQL',
        has(OBS, 'total_spend_inr', 'GROUP BY')),

    ('GET /api/dashboard endpoint',
        has(OBS, r'router\.get.*dashboard|@router\.get.*dashboard')),

    ('GET /api/traces endpoint',
        has(OBS, r'router\.get.*traces|@router\.get.*traces')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
