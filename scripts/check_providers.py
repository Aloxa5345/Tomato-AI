import ast, os, re, sys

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
    except:
        return False

GW = 'd:/TomatoAI/gateway/app'

checks = [
    ('1. OpenAI integrated',
        parse_ok(f'{GW}/providers/openai_provider.py') and
        has(f'{GW}/providers/openai_provider.py', 'AsyncOpenAI', 'gpt-4o-mini', 'chat.completions.create')),

    ('2. Anthropic integrated',
        parse_ok(f'{GW}/providers/anthropic_provider.py') and
        has(f'{GW}/providers/anthropic_provider.py', 'AsyncAnthropic', 'claude-3-haiku', 'messages.create')),

    ('3. Provider adapter (BaseProvider)',
        parse_ok(f'{GW}/providers/base.py') and
        has(f'{GW}/providers/base.py', 'class BaseProvider', 'class ProviderResponse', 'stream_chat')),

    ('4. Cheapest routing',
        has(f'{GW}/providers/registry.py', 'cheapest', 'cost_weight')),

    ('5. Fastest routing',
        has(f'{GW}/providers/registry.py', 'fastest', 'latency_weight')),

    ('6. Best-quality routing',
        has(f'{GW}/providers/registry.py', 'best_quality', 'quality_weight')),

    ('7. Automatic fallback',
        has(f'{GW}/providers/registry.py', 'tried', 'fallback', 'continue')),

    ('8a. Retries + backoff',
        parse_ok(f'{GW}/core/retry.py') and
        has(f'{GW}/core/retry.py', 'call_with_retry', 'MAX_RETRIES', '_backoff', 'asyncio.sleep')),

    ('8b. Circuit breaker',
        parse_ok(f'{GW}/core/circuit_breaker.py') and
        has(f'{GW}/core/circuit_breaker.py', 'closed', 'half_open', 'record_failure', 'record_success')),

    ('9a. SSE streaming',
        has(f'{GW}/api/chat.py', 'StreamingResponse', 'text/event-stream')),

    ('9b. Tool calls (OpenAI)',
        has(f'{GW}/providers/openai_provider.py', 'tool_calls', 'tool_choice')),

    ('9c. Tool calls (Anthropic)',
        has(f'{GW}/providers/anthropic_provider.py', 'tool_use', 'input_schema')),
]

ok_count = 0
for label, ok in checks:
    status = 'OK  ' if ok else 'FAIL'
    print(f'  {status}  {label}')
    if ok:
        ok_count += 1

print(f'\n  {ok_count}/{len(checks)} checks passed')
sys.exit(0 if ok_count == len(checks) else 1)
