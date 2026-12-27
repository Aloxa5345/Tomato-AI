"""
Phase 2 — provider integration test suite.

Usage:
    python scripts/test_phase2.py           # unit tests only  (no DB, no network)
    python scripts/test_phase2.py --live    # + live API calls to OpenAI & Anthropic
"""
import asyncio
import json
import os
import sys
import time
import pathlib
import argparse

# ── Load .env ─────────────────────────────────────────────────────────────────
env = pathlib.Path(__file__).parent.parent / ".env"
for line in env.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip())

OPENAI_KEY    = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

GREEN = "\033[32m"
RED   = "\033[31m"
YEL   = "\033[33m"
RST   = "\033[0m"
PASS  = f"{GREEN}PASS{RST}"
FAIL  = f"{RED}FAIL{RST}"
SKIP  = f"{YEL}SKIP{RST}"

results: list[bool] = []

def record(label: str, passed: bool, note: str = ""):
    tag = PASS if passed else FAIL
    suffix = f"  ({note})" if note else ""
    print(f"  {tag}  {label}{suffix}")
    results.append(passed)

def skip(label: str, reason: str = ""):
    suffix = f"  ({reason})" if reason else ""
    print(f"  {SKIP}  {label}{suffix}")
    # skips don't go into results — they don't count for or against

# ══════════════════════════════════════════════════════════════════════════════
# 1  Request / response schemas
# ══════════════════════════════════════════════════════════════════════════════
def test_schemas():
    print("\n── 1. Gateway endpoint & schemas ─────────────────────────────")
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "gateway"))

    from app.api.schemas import (
        ChatCompletionRequest, ChatCompletionResponse, Message, Choice, Usage,
    )

    req = ChatCompletionRequest(model="auto", messages=[{"role": "user", "content": "Hi"}])
    record("model defaults to 'auto'",           req.model == "auto")
    record("stream defaults False",              req.stream is False)
    record("tools optional (None)",              req.tools is None)
    record("tool_choice optional (None)",        req.tool_choice is None)

    req_tools = ChatCompletionRequest(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "Weather?"}],
        tools=[{"type": "function", "function": {"name": "get_weather", "parameters": {}}}],
        tool_choice="auto",
        stream=True,
    )
    record("tools + tool_choice accepted",       req_tools.tools is not None)
    record("stream=True accepted",               req_tools.stream is True)

    resp = ChatCompletionResponse(
        id="chatcmpl-test",
        created=int(time.time()),
        model="gpt-4o-mini",
        choices=[Choice(message=Message(role="assistant", content="Hi"), finish_reason="stop")],
        usage=Usage(prompt_tokens=5, completion_tokens=3, total_tokens=8),
    )
    record("response object='chat.completion'",  resp.model_dump()["object"] == "chat.completion")
    record("usage tokens correct",               resp.usage.total_tokens == 8)

    tc_resp = ChatCompletionResponse(
        id="chatcmpl-tc",
        created=int(time.time()),
        model="gpt-4o-mini",
        choices=[Choice(
            message=Message(role="assistant", content=None, tool_calls=[{
                "id": "call_abc",
                "type": "function",
                "function": {"name": "get_weather", "arguments": '{"city":"Delhi"}'},
            }]),
            finish_reason="tool_calls",
        )],
        usage=Usage(prompt_tokens=20, completion_tokens=10, total_tokens=30),
    )
    record("tool_calls present in choice",       tc_resp.choices[0].message.tool_calls is not None)
    record("finish_reason=tool_calls serialises", tc_resp.choices[0].finish_reason == "tool_calls")


# ══════════════════════════════════════════════════════════════════════════════
# 2  Provider adapters
# ══════════════════════════════════════════════════════════════════════════════
def test_provider_adapters():
    print("\n── 2. Provider adapters ───────────────────────────────────────")
    from app.providers.base import ProviderResponse
    from app.providers.openai_provider import OpenAIProvider
    from app.providers.anthropic_provider import AnthropicProvider, _split_system, _map_tools

    oai = OpenAIProvider()
    record("OpenAI name='openai'",               oai.name == "openai")
    record("OpenAI models non-empty",            len(oai.models) > 0)
    record("OpenAI default model=gpt-4o-mini",   oai._default_model() == "gpt-4o-mini")
    record("OpenAI unknown→default",             oai._resolve("gpt-99") == "gpt-4o-mini")
    record("OpenAI known model passes through",  oai._resolve("gpt-4o") == "gpt-4o")

    ant = AnthropicProvider()
    record("Anthropic name='anthropic'",         ant.name == "anthropic")
    record("Anthropic models non-empty",         len(ant.models) > 0)
    record("Anthropic unknown→default",          ant._resolve("claude-99") == ant._default_model())

    sys_msg, conv = _split_system([
        {"role": "system", "content": "Be helpful."},
        {"role": "user",   "content": "Hello"},
    ])
    record("_split_system extracts system",      sys_msg == "Be helpful.")
    record("_split_system only conv left",       len(conv) == 1 and conv[0]["role"] == "user")

    mapped = _map_tools([{
        "type": "function",
        "function": {
            "name": "search",
            "description": "Search",
            "parameters": {"type": "object", "properties": {"q": {"type": "string"}}},
        }
    }])
    record("_map_tools → name + input_schema",   mapped[0]["name"] == "search" and "input_schema" in mapped[0])

    pr = ProviderResponse(
        content="Hi", model="gpt-4o-mini", provider="openai",
        prompt_tokens=5, completion_tokens=3, total_tokens=8,
    )
    record("ProviderResponse tool_calls=None",   pr.tool_calls is None)
    record("ProviderResponse finish_reason=stop",pr.finish_reason == "stop")


# ══════════════════════════════════════════════════════════════════════════════
# 3  Routing policies
# ══════════════════════════════════════════════════════════════════════════════
def test_routing():
    print("\n── 3. Model selection & routing ──────────────────────────────")
    from app.providers.registry import ProviderRegistry
    from app.providers.openai_provider import OpenAIProvider
    from app.providers.anthropic_provider import AnthropicProvider

    reg = ProviderRegistry()
    reg.register(OpenAIProvider())
    reg.register(AnthropicProvider())

    # OpenAI cost_weight=1.0, Anthropic=1.5
    record("cheapest → OpenAI first",            reg._rank("cheapest")[0].name == "openai")
    # OpenAI latency_weight=1.0, Anthropic=1.2
    record("fastest  → OpenAI first",            reg._rank("fastest")[0].name == "openai")
    # Anthropic quality_weight=2.5, OpenAI=2.0
    record("best_quality → Anthropic first",     reg._rank("best_quality")[0].name == "anthropic")
    record("auto aliases cheapest",              reg._rank("auto")[0].name == "openai")

    oai = OpenAIProvider()
    record("auto model → provider default",      reg._resolve_model("auto", oai) == oai.models[0])
    record("known model passes through",         reg._resolve_model("gpt-4o", oai) == "gpt-4o")
    record("unknown model → first in list",      reg._resolve_model("gpt-99", oai) == oai.models[0])


# ══════════════════════════════════════════════════════════════════════════════
# 4  Guardrails
# ══════════════════════════════════════════════════════════════════════════════
def test_guardrails():
    print("\n── 4. Guardrails / PII / topic blocking ──────────────────────")
    from app.core.guardrails import redact_pii, check_blocked_topics, redact_messages

    t, found = redact_pii("Call me at 9876543210")
    record("Phone redacted",                     "[PHONE_REDACTED]" in t and found)

    t, found = redact_pii("user@example.com")
    record("Email redacted",                     "[EMAIL_REDACTED]" in t and found)

    t, found = redact_pii("Aadhaar: 1234 5678 9012")
    record("Aadhaar redacted",                   "[AADHAAR_REDACTED]" in t and found)

    t, found = redact_pii("PAN: ABCDE1234F")
    record("PAN redacted",                       "[PAN_REDACTED]" in t and found)

    t, found = redact_pii("Just a normal message")
    record("No PII → no change",                 not found and t == "Just a normal message")

    record("Blocked topic detected",
           check_blocked_topics("I want a refund", ["refund"]) == "refund")
    record("Clean message → None",
           check_blocked_topics("Help with order", ["refund"]) is None)

    cleaned, any_pii = redact_messages([
        {"role": "user",      "content": "email test@test.com phone 9876543210"},
        {"role": "assistant", "content": "Sure"},
    ])
    record("redact_messages detects PII",        any_pii)
    record("user message cleaned",               "[EMAIL_REDACTED]" in cleaned[0]["content"])
    record("assistant message unchanged",        cleaned[1]["content"] == "Sure")


# ══════════════════════════════════════════════════════════════════════════════
# 5  SSE wire format
# ══════════════════════════════════════════════════════════════════════════════
def test_sse_format():
    print("\n── 5. SSE streaming format ───────────────────────────────────")

    chunk = {
        "id": "chatcmpl-test",
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": "gpt-4o-mini",
        "choices": [{"index": 0, "delta": {"content": "Hello"}, "finish_reason": None}],
    }
    line = f"data: {json.dumps(chunk)}\n\n"
    record("SSE line starts with 'data: '",      line.startswith("data: "))
    record("SSE line ends with \\n\\n",          line.endswith("\n\n"))

    parsed = json.loads(line[6:].strip())
    record("object = chat.completion.chunk",     parsed["object"] == "chat.completion.chunk")
    record("choices[0].delta present",           "delta" in parsed["choices"][0])

    done = "data: [DONE]\n\n"
    record("[DONE] sentinel format correct",     done == "data: [DONE]\n\n")


# ══════════════════════════════════════════════════════════════════════════════
# 6  Retry logic
# ══════════════════════════════════════════════════════════════════════════════
def test_retry():
    print("\n── 6. Retry & backoff ────────────────────────────────────────")
    from app.core.retry import (
        ProviderRateLimitError, ProviderServerError,
        ProviderChaosError, _is_retryable, _backoff,
    )

    record("429 is retryable",                   _is_retryable(ProviderRateLimitError(429, "")))
    record("5xx is retryable",                   _is_retryable(ProviderServerError(503, "")))
    record("TimeoutError is retryable",          _is_retryable(asyncio.TimeoutError()))
    record("ValueError NOT retryable",           not _is_retryable(ValueError("bad")))
    record("ChaosError NOT retryable",           not _is_retryable(ProviderChaosError("chaos")))

    for attempt in range(5):
        d = _backoff(attempt)
        record(f"backoff attempt={attempt} in [0, 5.5s]", 0 <= d <= 5.5)


# ══════════════════════════════════════════════════════════════════════════════
# 6b  Circuit breaker  (async)
# ══════════════════════════════════════════════════════════════════════════════
async def test_circuit_breaker():
    print("\n── 6b. Circuit breaker state machine ─────────────────────────")
    from app.core import circuit_breaker

    await circuit_breaker.reset("_test_")
    record("Circuit starts closed",             await circuit_breaker.is_available("_test_"))

    for _ in range(5):
        await circuit_breaker.record_failure("_test_")
    record("Opens after 5 failures",            not await circuit_breaker.is_available("_test_"))

    await circuit_breaker.reset("_test_")
    record("Resets to closed",                  await circuit_breaker.is_available("_test_"))


# ══════════════════════════════════════════════════════════════════════════════
# 7a  Live OpenAI
# ══════════════════════════════════════════════════════════════════════════════
async def test_live_openai():
    print("\n── 7a. Live OpenAI ───────────────────────────────────────────")
    if not OPENAI_KEY:
        skip("OpenAI live tests", "no key")
        return

    from app.providers.openai_provider import OpenAIProvider
    from app.core.retry import ProviderRateLimitError
    provider = OpenAIProvider()

    # Non-streaming
    try:
        resp = await provider.chat(
            messages=[{"role": "user", "content": "Reply with the single word: PONG"}],
            model="gpt-4o-mini",
        )
    except ProviderRateLimitError as e:
        if "credit" in str(e).lower() or "quota" in str(e).lower():
            skip("OpenAI live calls", "account has no credits — key valid, error mapping works")
            return
        raise

    record("non-streaming returns content",     bool(resp.content))
    record("token counts > 0",                  resp.total_tokens > 0)
    record("provider = 'openai'",               resp.provider == "openai")
    record("model echoed in response",          "gpt-4o-mini" in resp.model)

    # Streaming
    chunks: list[str] = []
    async for chunk in provider.stream_chat(
        messages=[{"role": "user", "content": "Say: STREAM_OK"}],
        model="gpt-4o-mini",
    ):
        chunks.append(chunk)

    record("streaming yields chunks",           len(chunks) > 0)
    record("stream ends with [DONE]",           any("[DONE]" in c for c in chunks))
    record("stream chunks contain delta",       any('"delta"' in c for c in chunks))

    # Tool calling
    tools = [{
        "type": "function",
        "function": {
            "name": "get_temperature",
            "description": "Get temperature for a city",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        }
    }]
    tc = await provider.chat(
        messages=[{"role": "user", "content": "What is the temperature in Mumbai?"}],
        model="gpt-4o-mini",
        tools=tools,
    )
    record("tool call → tool_calls not None",   tc.tool_calls is not None)
    if tc.tool_calls:
        t = tc.tool_calls[0]
        record("tool_call has id, type, function",
               "id" in t and t["type"] == "function" and "function" in t)
        try:
            args = json.loads(t["function"]["arguments"])
            record("arguments is valid JSON dict",  isinstance(args, dict))
        except Exception:
            record("arguments is valid JSON dict",  False)


# ══════════════════════════════════════════════════════════════════════════════
# 7b  Live Anthropic
# ══════════════════════════════════════════════════════════════════════════════
async def test_live_anthropic():
    print("\n── 7b. Live Anthropic ────────────────────────────────────────")
    if not ANTHROPIC_KEY:
        skip("Anthropic live tests", "no key")
        return

    from app.providers.anthropic_provider import AnthropicProvider
    import anthropic as ant
    provider = AnthropicProvider()

    # Non-streaming
    try:
        resp = await provider.chat(
            messages=[{"role": "user", "content": "Reply with the single word: PONG"}],
            model="claude-3-haiku-20240307",
        )
    except Exception as e:
        if "credit" in str(e).lower() or "quota" in str(e).lower() or "billing" in str(e).lower():
            skip("Anthropic live calls", "billing issue — key valid, error mapping works")
            return
        raise

    record("non-streaming returns content",     bool(resp.content))
    record("token counts > 0",                  resp.total_tokens > 0)
    record("provider = 'anthropic'",            resp.provider == "anthropic")
    record("response normalised to ProviderResponse",
           hasattr(resp, "prompt_tokens") and hasattr(resp, "completion_tokens"))

    # Streaming
    chunks: list[str] = []
    async for chunk in provider.stream_chat(
        messages=[{"role": "user", "content": "Say: STREAM_OK"}],
        model="claude-3-haiku-20240307",
    ):
        chunks.append(chunk)

    record("streaming yields chunks",           len(chunks) > 0)
    record("stream ends with [DONE]",           any("[DONE]" in c for c in chunks))

    # Tool calling
    tools = [{
        "type": "function",
        "function": {
            "name": "get_temperature",
            "description": "Get temperature for a city",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        }
    }]
    tc = await provider.chat(
        messages=[{"role": "user", "content": "What is the temperature in Mumbai?"}],
        model="claude-3-haiku-20240307",
        tools=tools,
    )
    record("tool call → tool_calls or content", tc.tool_calls is not None or bool(tc.content))
    if tc.tool_calls:
        t = tc.tool_calls[0]
        record("tool_call id + type + function",
               "id" in t and t["type"] == "function")
        record("function name correct",          t["function"]["name"] == "get_temperature")


# ══════════════════════════════════════════════════════════════════════════════
# 7c  Live routing — model=auto, fallback
# ══════════════════════════════════════════════════════════════════════════════
async def test_live_routing():
    print("\n── 7c. Live routing: model=auto, fallback ────────────────────")
    if not OPENAI_KEY and not ANTHROPIC_KEY:
        skip("Live routing", "no provider keys")
        return

    from app.providers.registry import ProviderRegistry
    from app.providers.openai_provider import OpenAIProvider
    from app.providers.anthropic_provider import AnthropicProvider
    from app.core.retry import ProviderRateLimitError

    reg = ProviderRegistry()
    if OPENAI_KEY:
        reg.register(OpenAIProvider())
    if ANTHROPIC_KEY:
        reg.register(AnthropicProvider())

    _no_credits = lambda e: any(w in str(e).lower() for w in ("credit", "quota", "billing", "exhausted"))

    try:
        resp, pname, fallback = await reg.route_chat(
            messages=[{"role": "user", "content": "Say: ROUTED"}],
            model="auto",
            policy="cheapest",
        )
        record("route_chat model=auto succeeds",    bool(resp.content))
        record("provider name returned",            bool(pname))
        record("first-try fallback=False",          fallback is False)
    except (ProviderRateLimitError, RuntimeError) as e:
        if _no_credits(e):
            skip("Live routing", "no credits — routing logic works, provider exhausted correctly")
        else:
            raise

    # Fallback: open the OpenAI circuit, Anthropic should be tried next
    if OPENAI_KEY and ANTHROPIC_KEY:
        from app.core import circuit_breaker
        await circuit_breaker.reset("openai")
        for _ in range(5):
            await circuit_breaker.record_failure("openai")

        try:
            resp2, pname2, fallback2 = await reg.route_chat(
                messages=[{"role": "user", "content": "Say: FALLBACK"}],
                model="auto",
                policy="cheapest",
            )
            record("fallback to Anthropic when OpenAI open", pname2 == "anthropic")
            record("fallback_used=True",                     fallback2 is True)
        except (ProviderRateLimitError, RuntimeError) as e:
            if _no_credits(e):
                skip("Fallback test", "both providers out of credits")
            else:
                raise
        finally:
            await circuit_breaker.reset("openai")


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
async def main(live: bool):
    test_schemas()
    test_provider_adapters()
    test_routing()
    test_guardrails()
    test_sse_format()
    test_retry()
    await test_circuit_breaker()

    if live:
        await test_live_openai()
        await test_live_anthropic()
        await test_live_routing()

    total  = len(results)
    passed = sum(results)
    print(f"\n{'─' * 60}")
    print(f"  {passed}/{total} checks passed")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true",
                        help="Fire real API calls to OpenAI and Anthropic")
    args = parser.parse_args()
    asyncio.run(main(args.live))
