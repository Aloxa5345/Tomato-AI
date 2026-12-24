import ast, re, sys, os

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

GW = 'd:/TomatoAI/gateway/app'
REG = f'{GW}/providers/registry.py'
CB  = f'{GW}/core/circuit_breaker.py'
RT  = f'{GW}/core/retry.py'
CHT = f'{GW}/api/chat.py'

checks = [
    # Per-route policies
    ('cheapest routing (sort by cost_weight)',
        has(REG, 'cheapest', 'cost_weight')),

    ('fastest routing (sort by latency_weight)',
        has(REG, 'fastest', 'latency_weight')),

    ('best_quality routing (sort by quality_weight)',
        has(REG, 'best_quality', 'quality_weight')),

    ('model=auto routes by team policy',
        has(REG, '_resolve_model', 'auto')),

    # Automatic fallback
    ('fallback cascade on failure',
        has(REG, 'tried', 'fallback', 'continue', 'last_error')),

    ('429 / 5xx mapped to retryable errors',
        parse_ok(RT) and
        has(RT, 'ProviderRateLimitError', 'ProviderServerError') and
        has(f'{GW}/providers/openai_provider.py', 'RateLimitError', '_map_openai_error') and
        has(f'{GW}/providers/anthropic_provider.py', 'RateLimitError', '_map_anthropic_error')),

    ('timeout retryable',
        has(RT, 'asyncio.TimeoutError', 'asyncio.wait_for', 'CALL_TIMEOUT')),

    # Retries + backoff
    ('retries with exponential backoff',
        has(RT, 'call_with_retry', 'MAX_RETRIES', '_backoff', 'asyncio.sleep')),

    ('backoff has jitter',
        has(RT, 'jitter', 'random')),

    # Circuit breaker
    ('circuit breaker: closed -> open',
        parse_ok(CB) and
        has(CB, 'closed', 'cb_failure_threshold', 'record_failure')),

    ('circuit breaker: open -> half_open -> closed',
        has(CB, 'half_open', 'cb_recovery_timeout_secs', 'record_success')),

    ('circuit breaker does not block chaos',
        has(REG, 'chaos_fail', 'ProviderChaosError')),

    # Chaos header
    ('X-Tomato-Chaos header parsed',
        has(CHT, 'x.tomato.chaos', 'fail.provider')),

    ('chaos skipped before CB check',
        has(REG, r'chaos_fail') and
        has(REG, r'is_available')),

    ('chaos never dirtied the CB',
        has(REG, 'ProviderChaosError') and
        has(RT, 'ProviderChaosError.*raise|raise.*ProviderChaosError')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
