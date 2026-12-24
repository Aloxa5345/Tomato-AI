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

def exists(path):
    return os.path.exists(path)

GW = 'd:/TomatoAI/gateway/app'
FE = 'd:/TomatoAI/frontend/src/pages'
AG = 'd:/TomatoAI/agent/app'

checks = [
    ('1. React admin dashboard (App.jsx + pages)',
        exists(f'{FE}/Dashboard.jsx') and
        exists(f'{FE}/Teams.jsx') and
        exists(f'{FE}/Traces.jsx') and
        exists(f'{FE}/Prompts.jsx')),

    ('2. Team management UI',
        has(f'{FE}/Teams.jsx',
            'create', 'routing_policy', 'budget_inr', 'blocked_topics')),

    ('3. API-key management UI',
        has(f'{FE}/Teams.jsx',
            'revokeKey|revoke', 'addKey|New Key', 'api_key')),

    ('4. Budget dashboard (INR spend)',
        has(f'{FE}/Dashboard.jsx',
            'total_spend_inr', 'budget')),

    ('5. p50 and p95 latency display',
        has(f'{FE}/Dashboard.jsx',
            'p50_latency_ms', 'p95_latency_ms') and
        has(f'{GW}/api/observability.py',
            'PERCENTILE_CONT.*0.50', 'PERCENTILE_CONT.*0.95')),

    ('6. Error rate and team spending',
        has(f'{FE}/Dashboard.jsx',
            'error_rate_pct', 'errors') and
        has(f'{GW}/api/observability.py',
            'error_rate_pct', 'total_spend_inr')),

    ('7. Mock orders database',
        parse_ok(f'{AG}/mock_orders.py') and
        has(f'{AG}/mock_orders.py',
            'ORD-001', 'ORD-002', 'amount_inr', 'refund_status')),

    ('8. AI refund-resolution agent',
        parse_ok(f'{AG}/agent.py') and
        has(f'{AG}/agent.py',
            'run_agent', 'get_order', 'check_refund_eligibility', 'process_refund')),

    ('9. Agent calls through gateway',
        has(f'{AG}/agent.py',
            'GATEWAY_URL', '/v1/chat/completions', 'Bearer')),

    ('10. Request traces display',
        has(f'{FE}/Traces.jsx',
            'provider', 'latency_ms', 'cache_hit', 'fallback_used') and
        has(f'{GW}/api/observability.py',
            'GET.*traces|router.get.*traces', 'created_at')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
