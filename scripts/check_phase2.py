"""Phase 2 audit: verify all 7 items against gateway source."""
import re, pathlib, sys

def has(path, *patterns):
    try:
        src = pathlib.Path(path).read_text(encoding='utf-8')
        return all(re.search(p, src) for p in patterns)
    except FileNotFoundError:
        return False

CHT  = 'gateway/app/api/chat.py'
SCH  = 'gateway/app/api/schemas.py'
OAI  = 'gateway/app/providers/openai_provider.py'
ANT  = 'gateway/app/providers/anthropic_provider.py'
REG  = 'gateway/app/providers/registry.py'
BASE = 'gateway/app/providers/base.py'

checks = [
    # 1. Gateway endpoint
    ('1. POST /v1/chat/completions',
        has(CHT, r'@router\.post.*v1/chat/completions')),
    # 2. Provider integration
    ('2a. OpenAI connected',
        has(OAI, r'AsyncOpenAI', r'chat\.completions\.create')),
    ('2b. Anthropic connected',
        has(ANT, r'AsyncAnthropic', r'messages\.create')),
    # 3. Adapters → common ProviderResponse
    ('3a. OpenAI adapter normalises response',
        has(OAI, r'ProviderResponse', r'prompt_tokens', r'completion_tokens')),
    ('3b. Anthropic adapter normalises response',
        has(ANT, r'ProviderResponse', r'input_tokens', r'output_tokens')),
    # 4. model=auto + routing policies
    ('4a. model=auto default in schema',
        has(SCH, r'model.*=.*auto')),
    ('4b. cheapest/fastest/best_quality routing',
        has(REG, r'cheapest', r'fastest', r'best_quality', r'cost_weight', r'latency_weight')),
    # 5. Streaming SSE
    ('5a. StreamingResponse + text/event-stream',
        has(CHT, r'StreamingResponse', r'text/event-stream')),
    ('5b. SSE chunk format + [DONE] sentinel',
        has(CHT, r'chat\.completion\.chunk') and has(ANT, r'\[DONE\]') and has(OAI, r'\[DONE\]')),
    ('5c. Both providers implement stream_chat',
        has(OAI, r'async def stream_chat') and has(ANT, r'async def stream_chat')),
    # 6. Tool calling
    ('6a. tools + tool_choice in request schema',
        has(SCH, r'tools.*Optional', r'tool_choice')),
    ('6b. OpenAI tool_calls forwarded + normalised',
        has(OAI, r'tool_calls', r'"name"', r'"arguments"')),
    ('6c. Anthropic tools mapped to input_schema',
        has(ANT, r'_map_tools', r'input_schema', r'tool_use')),
    ('6d. tool_calls in gateway response',
        has(CHT, r'result\.tool_calls', r'finish_reason')),
    # 7. Both providers registered
    ('7.  Both providers auto-registered from .env',
        has(REG, r'OpenAIProvider', r'AnthropicProvider', r'openai_api_key', r'anthropic_api_key')),
]

ok = 0
for label, passed in checks:
    status = 'OK  ' if passed else 'FAIL'
    print(f'  {status}  {label}')
    if passed:
        ok += 1

print(f'\n  {ok}/{len(checks)} checks passed')
sys.exit(0 if ok == len(checks) else 1)
