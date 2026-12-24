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

AG = 'd:/TomatoAI/agent/app'
MO = f'{AG}/mock_orders.py'
AG_PY = f'{AG}/agent.py'
AG_MAIN = f'{AG}/main.py'
GW_OBS = 'd:/TomatoAI/gateway/app/api/observability.py'
FE_TRACES = 'd:/TomatoAI/frontend/src/pages/Traces.jsx'
FE_AGENT  = 'd:/TomatoAI/frontend/src/pages/Agent.jsx'

checks = [
    # ── Mock orders database ──────────────────────────────────────────────────
    ('mock orders: multiple orders with realistic data',
        has(MO, 'ORD-001', 'ORD-002', 'ORD-003', 'ORD-004')),

    ('mock orders: get_order() function',
        has(MO, 'def get_order')),

    ('mock orders: check_refund_eligibility() function',
        has(MO, 'def check_refund_eligibility')),

    ('mock orders: process_refund() function',
        has(MO, 'def process_refund')),

    # ── Tool definitions ──────────────────────────────────────────────────────
    ('tools defined in OpenAI format',
        has(AG_PY, 'type.*function', 'function.*name', 'parameters')),

    ('three tools registered',
        has(AG_PY, 'get_order', 'check_refund_eligibility', 'process_refund')),

    ('tool handlers dispatch to mock DB',
        has(AG_PY, 'TOOL_HANDLERS', 'get_order.*args', 'check_refund_eligibility.*args')),

    # ── All model calls through gateway ──────────────────────────────────────
    ('agent calls gateway URL not provider directly',
        has(AG_PY, 'GATEWAY_URL', r'/v1/chat/completions')),

    ('agent sends Bearer token',
        has(AG_PY, 'Authorization.*Bearer|Bearer.*Authorization')),

    ('no direct openai/anthropic import in agent',
        not has(AG_PY, r'^from openai|^import openai|^from anthropic|^import anthropic')),

    # ── Tool-call loop ────────────────────────────────────────────────────────
    ('agent loop handles tool_calls finish_reason',
        has(AG_PY, 'tool_calls', 'finish_reason')),

    ('agent iterates tool calls and returns results',
        has(AG_PY, 'tool_call_id', 'role.*tool|tool.*role')),

    ('agent loop has depth limit',
        has(AG_PY, 'range.*10|max.*iteration|iteration')),

    # ── Traces visible ────────────────────────────────────────────────────────
    ('agent run() returns trace field',
        has(AG_PY, 'trace', 'iteration', 'cost_inr')),

    ('agent traces shown in frontend',
        has(FE_AGENT, 'trace', 'tool_call', 'provider')),

    ('gateway traces table captures agent requests',
        has(GW_OBS, 'traces', 'team_id')),

    # ── HTTP server ───────────────────────────────────────────────────────────
    ('agent has FastAPI server',
        parse_ok(AG_MAIN) and
        has(AG_MAIN, 'FastAPI')),

    ('agent exposes /orders for mock DB inspection',
        has(AG_MAIN, 'orders')),
]

ok = 0
for label, passed in checks:
    s = 'OK  ' if passed else 'FAIL'
    print(f'  {s}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
