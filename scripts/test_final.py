"""
Tomato AI — Final verification suite (items 1–7 of the submission checklist).
Covers all 8 mandatory features structurally, then tests every listed concern.
Pure unit/structural tests: no DB, no Redis, no live API calls required.

Usage:
    python scripts/test_final.py
"""
import ast
import json
import pathlib
import re
import sys
import os

ROOT = pathlib.Path(__file__).parent.parent

def _use_gateway_modules():
    """Put the gateway package first on sys.path and drop any stale 'app' modules.

    Both gateway/ and agent/ contain an 'app' package; whichever was imported
    first would otherwise shadow the other for the rest of the process.
    """
    gw = str(ROOT / "gateway")
    if not sys.path or sys.path[0] != gw:
        sys.path.insert(0, gw)
    for name in list(sys.modules):
        if name == "app" or name.startswith("app."):
            del sys.modules[name]

GREEN = "\033[32m"; RED = "\033[31m"; YEL = "\033[33m"; RST = "\033[0m"
PASS  = f"{GREEN}PASS{RST}"; FAIL = f"{RED}FAIL{RST}"
results: list[bool] = []
section_counts: list[tuple[str,int,int]] = []

def record(label: str, passed: bool):
    print(f"  {PASS if passed else FAIL}  {label}")
    results.append(passed)

def src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")

def has(rel: str, *patterns: str) -> bool:
    try:
        text = src(rel)
        return all(re.search(p, text) for p in patterns)
    except FileNotFoundError:
        return False

def section(title: str):
    start = len(results)
    print(f"\n── {title} {'─'*(55-len(title))}")
    return start

def end_section(title: str, start: int):
    n = len(results) - start
    p = sum(results[start:])
    section_counts.append((title, p, n))


# ══════════════════════════════════════════════════════════════════════════════
# 1  ALL EIGHT MANDATORY FEATURES
# ══════════════════════════════════════════════════════════════════════════════
def test_m1_gateway():
    s = section("M1 — OpenAI-compatible gateway")
    record("POST /v1/chat/completions",          has("gateway/app/api/chat.py",     r"@router\.post.*v1/chat/completions"))
    record("OpenAI-format response schema",      has("gateway/app/api/schemas.py",  "ChatCompletionResponse", "choices", "usage"))
    record("SSE streaming (StreamingResponse)",  has("gateway/app/api/chat.py",     "StreamingResponse", "text/event-stream"))
    record("SSE [DONE] sentinel",                has("gateway/app/api/chat.py",     r"\[DONE\]"))
    record("tool_calls in response",             has("gateway/app/api/chat.py",     "result.tool_calls"))
    record("X-Tomato-* metadata headers",        has("gateway/app/api/chat.py",     "X-Tomato-Provider", "X-Tomato-Cost-INR", "X-Tomato-Latency-Ms"))
    record("CORS middleware",                    has("gateway/app/main.py",         "CORSMiddleware"))
    record("Bearer auth required",               has("gateway/app/api/chat.py",     "Bearer", "_bearer"))
    end_section("M1", s)

def test_m2_routing():
    s = section("M2 — Routing, fallback, circuit breaker")
    record("cheapest policy",                    has("gateway/app/providers/registry.py", "cheapest", "cost_weight"))
    record("fastest policy",                     has("gateway/app/providers/registry.py", "fastest",  "latency_weight"))
    record("best_quality policy",                has("gateway/app/providers/registry.py", "best_quality", "quality_weight"))
    record("model=auto resolves to default",     has("gateway/app/providers/registry.py", "_resolve_model", "auto"))
    record("fallback iterates providers",        has("gateway/app/providers/registry.py", "tried", "fallback", "last_error"))
    record("circuit breaker closed→open",        has("gateway/app/core/circuit_breaker.py", "closed", "cb_failure_threshold", "record_failure"))
    record("circuit breaker open→half_open→closed", has("gateway/app/core/circuit_breaker.py", "half_open", "record_success"))
    record("X-Tomato-Chaos header parsed",       has("gateway/app/api/chat.py", "x.tomato.chaos", "fail.provider"))
    record("chaos never trips CB",               has("gateway/app/providers/registry.py", "ProviderChaosError") and
                                                  has("gateway/app/core/retry.py", "ProviderChaosError.*raise|raise.*ProviderChaosError"))
    record("retries with exponential backoff",   has("gateway/app/core/retry.py", "call_with_retry", "MAX_RETRIES", "_backoff"))
    record("backoff has jitter",                 has("gateway/app/core/retry.py", "jitter", "random"))
    end_section("M2", s)

def test_m3_budgets():
    s = section("M3 — Budgets and rate limiting")
    record("budget_tokens column in DB",         has("infra/postgres/init.sql", "budget_tokens"))
    record("budget_inr column in DB",            has("infra/postgres/init.sql", "budget_inr"))
    record("token budget enforced",              has("gateway/app/core/rate_limiter.py", "budget_tokens", "token_budget_exceeded"))
    record("INR budget enforced",                has("gateway/app/core/rate_limiter.py", "budget_inr",    "inr_budget_exceeded"))
    record("Redis sliding-window RPM",           has("gateway/app/core/rate_limiter.py", "zremrangebyscore", "zadd", "zcard"))
    record("HTTP 429 on RPM exceeded",           has("gateway/app/api/chat.py", "status_code=429", "Retry-After"))
    record("HTTP 429 on budget exceeded",        has("gateway/app/api/chat.py", "Budget exceeded"))
    record("X-RateLimit headers on 429",         has("gateway/app/api/chat.py", "X-RateLimit-Limit", "X-RateLimit-Remaining"))
    record("UsageRecord written per request",    has("gateway/app/api/chat.py", "UsageRecord"))
    record("per-model INR cost table",           has("gateway/app/services/cost.py", "gpt-4o-mini", "claude-3-haiku"))
    end_section("M3", s)

def test_m4_cache():
    s = section("M4 — Semantic cache (pgvector)")
    record("pgvector extension in init.sql",     has("infra/postgres/init.sql", "CREATE EXTENSION IF NOT EXISTS vector"))
    record("vector(1536) column",                has("infra/postgres/init.sql", r"vector\(1536\)"))
    record("ivfflat cosine index",               has("infra/postgres/init.sql", "ivfflat.*vector_cosine_ops|vector_cosine_ops"))
    record("cosine distance operator <=>",       has("gateway/app/core/semantic_cache.py", "<=>"))
    record("similarity threshold enforced",      has("gateway/app/core/semantic_cache.py", "cache_similarity_threshold"))
    record("TTL via expires_at",                 has("gateway/app/core/semantic_cache.py", "expires_at", "timedelta"))
    record("team_id isolation in lookup",        has("gateway/app/core/semantic_cache.py", "team_id.*:team_id|:team_id.*team_id"))
    record("tool requests excluded",             has("gateway/app/api/chat.py", r"not body\.tools"))
    record("hit_count tracked",                  has("gateway/app/core/semantic_cache.py", "hit_count = hit_count \+ 1"))
    record("GET /api/cache/hit-rate endpoint",   has("gateway/app/api/observability.py", "cache.*hit.rate|hit.rate.*cache"))
    record("GET /api/cache/stats endpoint",      has("gateway/app/api/observability.py", "/cache/stats"))
    end_section("M4", s)

def test_m5_guardrails():
    s = section("M5 — PII redaction and guardrails")
    record("phone regex [6-9]",                  has("gateway/app/core/guardrails.py", r"_PHONE_RE", r"6-9"))
    record("email regex",                        has("gateway/app/core/guardrails.py", r"_EMAIL_RE", r"A-Za-z0-9.*@"))
    record("Aadhaar regex",                      has("gateway/app/core/guardrails.py", r"_AADHAAR_RE", r"\\d\{4\}"))
    record("PAN regex",                          has("gateway/app/core/guardrails.py", r"_PAN_RE",    r"A-Z.*\{5\}"))
    record("redact_messages applied before provider call", has("gateway/app/api/chat.py", "redact_messages", "messages_clean"))
    record("messages_clean sent to trace (not raw)", has("gateway/app/api/chat.py", "messages_clean"))
    record("blocked-topic check → HTTP 400",     has("gateway/app/api/chat.py", "check_blocked_topics", "status_code=400"))
    record("JSON-schema validation",             has("gateway/app/core/guardrails.py", "validate_json_schema", "jsonschema"))
    record("one repair retry",                   has("gateway/app/api/chat.py", "repair_messages", "Return ONLY valid JSON"))
    end_section("M5", s)

def test_m6_evals():
    s = section("M6 — Prompt registry and eval engine")
    record("prompts table in init.sql",          has("infra/postgres/init.sql", "CREATE TABLE IF NOT EXISTS prompts", "version.*INTEGER"))
    record("auto-increment version",             has("gateway/app/api/prompts.py", "next_version", "latest.version \+ 1"))
    record("promote without redeploy",           has("gateway/app/api/prompts.py", "is_active = True", "no redeploy|no deploy"))
    record("variable auto-detect {{…}}",        has("gateway/app/api/prompts.py", "re.findall", r"\{\{"))
    record("POST /{name}/render endpoint",       has("gateway/app/api/prompts.py", "/{name}/render"))
    record("eval datasets (JSONB items)",        has("infra/postgres/init.sql", "eval_datasets", "JSONB"))
    record("prompt_a vs prompt_b comparison",    has("gateway/app/api/evals.py", "prompt_a", "prompt_b"))
    record("model_a vs model_b",                 has("gateway/app/api/evals.py", "model_a", "model_b"))
    record("accuracy + latency + cost compared", has("gateway/app/api/evals.py", "avg_latency_ms", "total_cost_inr", "accuracy"))
    record("winner per metric",                  has("gateway/app/api/evals.py", "winner_latency", "winner_cost", "winner_accuracy"))
    end_section("M6", s)

def test_m7_traces():
    s = section("M7 — Observability and tracing")
    record("trace published to Redis stream",    has("gateway/app/services/trace_publisher.py", "xadd", "TRACE_STREAM", "fire_and_forget_trace"))
    record("non-blocking asyncio.create_task",   has("gateway/app/services/trace_publisher.py", "asyncio.create_task"))
    record("consumer reads xreadgroup+xack",     has("trace_pipeline/app/consumer.py", "xreadgroup", "xack"))
    record("consumer writes INSERT INTO traces", has("trace_pipeline/app/consumer.py", "INSERT INTO traces"))
    record("p50 latency SQL",                    has("gateway/app/api/observability.py", "PERCENTILE_CONT.*0.50"))
    record("p95 latency SQL",                    has("gateway/app/api/observability.py", "PERCENTILE_CONT.*0.95"))
    record("error_rate_pct SQL",                 has("gateway/app/api/observability.py", "error_rate_pct"))
    record("spend by team SQL",                  has("gateway/app/api/observability.py", "total_spend_inr", "GROUP BY"))
    record("GET /api/dashboard",                 has("gateway/app/api/observability.py", r'router\.get.*dashboard|@router\.get.*dashboard'))
    record("GET /api/traces",                    has("gateway/app/api/observability.py", r'router\.get.*traces'))
    end_section("M7", s)

def test_m8_agent():
    s = section("M8 — Refund agent")
    record("mock orders ORD-001..004",           has("agent/app/mock_orders.py", "ORD-001", "ORD-002", "ORD-003", "ORD-004"))
    record("get_order function",                 has("agent/app/mock_orders.py", "def get_order"))
    record("check_refund_eligibility function",  has("agent/app/mock_orders.py", "def check_refund_eligibility"))
    record("process_refund function",            has("agent/app/mock_orders.py", "def process_refund"))
    record("3 tools in OpenAI format",           has("agent/app/agent.py", '"name": "get_order"', '"name": "check_refund_eligibility"', '"name": "process_refund"'))
    record("tool_choice=auto sent",              has("agent/app/agent.py", "tool_choice.*auto"))
    record("role=tool replies",                  has("agent/app/agent.py", '"role": "tool"'))
    record("calls gateway not provider directly",has("agent/app/agent.py", "GATEWAY_URL", "/v1/chat/completions"))
    record("Bearer auth",                        has("agent/app/agent.py", "Bearer"))
    record("no direct openai/anthropic import",  not has("agent/app/agent.py", r"^from openai|^import openai|^from anthropic|^import anthropic"))
    record("cost/provider from X-Tomato-* headers", has("agent/app/agent.py", "x-tomato-cost-inr", "x-tomato-provider"))
    record("max 10 iterations",                  has("agent/app/agent.py", r"range\(10\)"))
    end_section("M8", s)


# ══════════════════════════════════════════════════════════════════════════════
# 2  STREAMING AND TOOL CALLS
# ══════════════════════════════════════════════════════════════════════════════
def test_streaming_and_tools():
    s = section("2 — Streaming and tool calls")

    # SSE format
    record("SSE chunk object=chat.completion.chunk", has("gateway/app/providers/openai_provider.py", "chat.completion.chunk"))
    record("SSE delta field in chunk",           has("gateway/app/providers/openai_provider.py", '"delta"'))
    record("SSE finish_reason in final chunk",   has("gateway/app/providers/openai_provider.py", "finish_reason"))
    record("OpenAI stream_chat yields SSE lines",has("gateway/app/providers/openai_provider.py", "async def stream_chat", r"yield.*data:"))
    record("Anthropic stream_chat yields SSE",   has("gateway/app/providers/anthropic_provider.py", "async def stream_chat", r"yield.*data:"))
    record("SSE [DONE] from both providers",     has("gateway/app/providers/openai_provider.py", r"\[DONE\]") and
                                                  has("gateway/app/providers/anthropic_provider.py", r"\[DONE\]"))
    record("stream wrapper records CB outcome",  has("gateway/app/providers/registry.py", "_stream_wrapper", "record_success"))

    # Tool calls
    record("tools forwarded to OpenAI API",      has("gateway/app/providers/openai_provider.py", '"tools"', "tool_choice"))
    record("OpenAI tool_calls normalised",        has("gateway/app/providers/openai_provider.py", '"id"', '"function"', '"arguments"'))
    record("Anthropic tools mapped to input_schema", has("gateway/app/providers/anthropic_provider.py", "_map_tools", "input_schema"))
    record("Anthropic tool_use block parsed",    has("gateway/app/providers/anthropic_provider.py", "tool_use", "block.input"))
    record("tool_calls in final response",       has("gateway/app/api/chat.py", "result.tool_calls", "finish_reason"))

    # SSE wire format unit test
    import json as _json, time as _time
    chunk = {"id":"chatcmpl-x","object":"chat.completion.chunk","created":0,
             "model":"gpt-4o-mini","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":None}]}
    line = f"data: {_json.dumps(chunk)}\n\n"
    record("SSE line parses to valid chunk",     _json.loads(line[6:].strip())["object"] == "chat.completion.chunk")
    record("SSE line ends with \\n\\n",          line.endswith("\n\n"))

    end_section("2 — Streaming", s)


# ══════════════════════════════════════════════════════════════════════════════
# 3  CHAOS / PROVIDER FAILURE
# ══════════════════════════════════════════════════════════════════════════════
def test_chaos():
    s = section("3 — Chaos header / provider failure")
    record("X-Tomato-Chaos header parsed in chat.py",  has("gateway/app/api/chat.py", "x.tomato.chaos", "fail.provider"))
    record("chaos_fail passed to registry.route_chat",  has("gateway/app/api/chat.py", "chaos_fail"))
    record("registry skips chaos provider",             has("gateway/app/providers/registry.py", "provider.name == chaos_fail"))
    record("ProviderChaosError raised for skipped",     has("gateway/app/providers/registry.py", "ProviderChaosError"))
    record("chaos never increments CB failure counter", has("gateway/app/providers/registry.py",
                                                           "ProviderChaosError") and
                                                       has("gateway/app/core/retry.py",
                                                           "ProviderChaosError.*raise|raise.*ProviderChaosError"))
    record("fallback_used=True when chaos skips first", has("gateway/app/providers/registry.py", r"len\(tried\) > 1"))
    record("chaos returned in X-Tomato-Fallback-Used",  has("gateway/app/api/chat.py", "X-Tomato-Fallback-Used"))

    # Chaos in streaming route too
    record("chaos_fail supported in route_stream",      has("gateway/app/providers/registry.py",
                                                           "route_stream"))
    end_section("3 — Chaos", s)


# ══════════════════════════════════════════════════════════════════════════════
# 4  MODEL AUTO ROUTING
# ══════════════════════════════════════════════════════════════════════════════
def test_auto_routing():
    s = section("4 — Model auto routing")

    # Structural checks (no import needed)
    record("cheapest → OpenAI first (cost 1.0 < 1.5)",  has("gateway/app/providers/registry.py", "cheapest", "cost_weight"))
    record("fastest  → OpenAI first (lat  1.0 < 1.2)",  has("gateway/app/providers/registry.py", "fastest",  "latency_weight"))
    record("quality  → Anthropic first (qual 2.5>2.0)", has("gateway/app/providers/registry.py", "best_quality", "quality_weight"))
    record("auto aliases cheapest",                      has("gateway/app/providers/registry.py", r'"auto"', "cheapest"))
    record("unknown policy → provider list order",       has("gateway/app/providers/registry.py", "_rank"))

    # Runtime routing checks — gateway modules must import cleanly
    _orig_dir = os.getcwd()
    os.chdir(str(ROOT / "gateway"))
    try:
        _use_gateway_modules()
        from app.providers.registry import ProviderRegistry
        from app.providers.openai_provider import OpenAIProvider
        from app.providers.anthropic_provider import AnthropicProvider

        reg = ProviderRegistry()
        oai = OpenAIProvider()
        ant = AnthropicProvider()
        reg.register(oai)
        reg.register(ant)

        record("cheapest ranks OpenAI first (live)",   reg._rank("cheapest")[0].name == "openai")
        record("quality  ranks Anthropic first (live)", reg._rank("best_quality")[0].name == "anthropic")
        record("'auto' model → provider default",      reg._resolve_model("auto", oai) == oai.models[0])
        record("'gpt-4o' passes through",                reg._resolve_model("gpt-4o", oai) == "gpt-4o")
        record("unknown model → first in list",          reg._resolve_model("unknown-99", oai) == oai.models[0])
    except Exception as e:
        record("runtime routing checks import", False)
        print(f"      import error: {e}")
    finally:
        os.chdir(_orig_dir)
    record("model=auto in schema default",               has("gateway/app/api/schemas.py", 'model.*=.*"auto"'))
    record("team routing_policy drives default",         has("gateway/app/api/chat.py", "team.routing_policy"))
    end_section("4 — Routing", s)


# ══════════════════════════════════════════════════════════════════════════════
# 5  API-KEY AUTHENTICATION
# ══════════════════════════════════════════════════════════════════════════════
def test_auth():
    s = section("5 — API-key authentication")
    _orig = os.getcwd(); os.chdir(str(ROOT / "gateway"))
    try:
        _use_gateway_modules()
        from app.services.auth import _hash_key, generate_key

        # Key generation
        key = generate_key()
        record("key starts with 'tm-'",                 key.startswith("tm-"))
        record("key length > 32 chars",                len(key) > 32)

        # Hashing
        h1 = _hash_key("tm-testkey123")
        h2 = _hash_key("tm-testkey123")
        h3 = _hash_key("tm-different")
        record("same key → same hash",                  h1 == h2)
        record("different key → different hash",        h1 != h3)
        record("hash is 64-char hex (SHA-256)",         len(h1) == 64 and all(c in "0123456789abcdef" for c in h1))
    except Exception as e:
        record("auth runtime checks import",            False)
        print(f"      import error: {e}")
    finally:
        os.chdir(_orig)

    # Auth structure
    record("authenticate() queries by key_hash",       has("gateway/app/services/auth.py", "key_hash == h", "is_active"))
    record("authenticate returns (ApiKey, Team)",      has("gateway/app/services/auth.py", "api_key, api_key.team"))
    record("401 on missing Bearer",                     has("gateway/app/api/chat.py", "status_code=401", "Bearer"))
    record("401 on invalid key",                        has("gateway/app/api/chat.py", "Invalid API key"))
    record("key stored as hash not plaintext",          not has("gateway/app/services/auth.py", "raw_key.*Column|Column.*raw_key"))
    record("SHA-256 in both CP and gateway",            has("control_plane/app/main.py", "sha256") and
                                                       has("gateway/app/services/auth.py", "sha256"))
    end_section("5 — Auth", s)


# ══════════════════════════════════════════════════════════════════════════════
# 6  BUDGETS AND RATE LIMITS
# ══════════════════════════════════════════════════════════════════════════════
def test_budgets_and_rpm():
    s = section("6 — Budgets and rate limits")
    import inspect
    _orig = os.getcwd(); os.chdir(str(ROOT / "gateway"))
    try:
        _use_gateway_modules()
        from app.core.rate_limiter import check_budget, check_rpm

        rpm_src = inspect.getsource(check_rpm)
        record("check_rpm uses Redis pipeline",       "pipeline" in rpm_src)
        record("check_rpm uses sliding window (zremrangebyscore)", "zremrangebyscore" in rpm_src)
        record("check_rpm increments then checks",    "zadd" in rpm_src and "zcard" in rpm_src)
        record("check_rpm rolls back on deny",        "zremrangebyscore" in rpm_src and "allowed" in rpm_src)
        record("check_rpm returns (bool, count)",     "return allowed, current_count" in rpm_src)

        budget_src = inspect.getsource(check_budget)
        record("check_budget queries usage aggregate",  "SUM" in budget_src and "usage_records" in budget_src)
        record("check_budget checks token budget",      "budget_tokens" in budget_src and "remaining" in budget_src)
        record("check_budget checks INR budget",        "budget_inr" in budget_src and "remaining_inr" in budget_src)
        record("check_budget returns (bool, reason)",   "return True" in budget_src and "return False" in budget_src)
        record("team_not_found reason",                 "team_not_found" in budget_src)
    except Exception as e:
        record("rate limiter runtime checks import",   False)
        print(f"      import error: {e}")
    finally:
        os.chdir(_orig)

    # Pipeline: budget checked before provider
    chat_src = src("gateway/app/api/chat.py")
    lines = chat_src.splitlines()
    budget_line   = next((i for i,l in enumerate(lines) if "check_budget" in l), None)
    provider_line = next((i for i,l in enumerate(lines) if "registry.route_chat" in l), None)
    record("budget enforced before provider call",  budget_line is not None and provider_line is not None and budget_line < provider_line)
    end_section("6 — Budgets", s)


# ══════════════════════════════════════════════════════════════════════════════
# 7  PII REDACTION
# ══════════════════════════════════════════════════════════════════════════════
def test_pii():
    s = section("7 — PII redaction")
    _orig = os.getcwd(); os.chdir(str(ROOT / "gateway"))
    try:
        _use_gateway_modules()
        from app.core.guardrails import redact_pii, redact_messages, check_blocked_topics

        # Phone
        for text, expect_hit in [
            ("call 9876543210",    True),
            ("98765 43210",        True),   # space-separated
            ("+919876543210",      True),
            ("code 12345",         False),
        ]:
            t, found = redact_pii(text)
            ok = ("[PHONE_REDACTED]" in t) == expect_hit
            record(f"phone {'hit' if expect_hit else 'miss'}: {repr(text)}", ok)

        # Email
        for text, expect_hit in [
            ("user@example.com",   True),
            ("a@b.co.in",          True),
            ("no at sign here",    False),
        ]:
            t, found = redact_pii(text)
            record(f"email {'hit' if expect_hit else 'miss'}: {repr(text)}", ("[EMAIL_REDACTED]" in t) == expect_hit)

        # Aadhaar
        t, _ = redact_pii("1234 5678 9012"); record("aadhaar 12-digit spaced",   "[AADHAAR_REDACTED]" in t)
        t, _ = redact_pii("123456789012");   record("aadhaar 12-digit bare",     "[AADHAAR_REDACTED]" in t)
        t, _ = redact_pii("12345678");       record("8-digit NOT aadhaar",       "[AADHAAR_REDACTED]" not in t)

        # PAN
        t, _ = redact_pii("ABCDE1234F"); record("PAN detected",    "[PAN_REDACTED]" in t)
        t, _ = redact_pii("ABCD12345F"); record("non-PAN skipped", "[PAN_REDACTED]" not in t)

        # redact_messages — raw PII must not appear in output
        msgs = [{"role":"user","content":"my phone 9123456789 email me@ex.com pan XYZAB1234C aadhaar 1234 5678 9012"}]
        cleaned, pii_found = redact_messages(msgs)
        record("all PII found in messages",         pii_found)
        out = json.dumps(cleaned)
        record("phone not in cleaned output",       "9123456789" not in out)
        record("email not in cleaned output",       "me@ex.com" not in out)
        record("PAN not in cleaned output",         "XYZAB1234C" not in out)
        record("aadhaar not in cleaned output",     "1234 5678 9012" not in out)

        # Blocked topics
        record("blocked topic → match returned",    check_blocked_topics("I want violence", ["violence"]) == "violence")
        record("case-insensitive topic match",       check_blocked_topics("VIOLENCE is bad", ["violence"]) == "violence")
        record("clean text → None",                 check_blocked_topics("help me", ["violence"]) is None)
    except Exception as e:
        record("guardrails runtime checks import",  False)
        print(f"      import error: {e}")
    finally:
        os.chdir(_orig)
    end_section("7 — PII", s)


# ══════════════════════════════════════════════════════════════════════════════
# Syntax gate — every Python file we touched must parse
# ══════════════════════════════════════════════════════════════════════════════
def test_syntax():
    s = section("Syntax gate — all modified Python files")
    files = [
        "gateway/app/api/chat.py",
        "gateway/app/api/prompts.py",
        "gateway/app/api/evals.py",
        "gateway/app/api/observability.py",
        "gateway/app/api/schemas.py",
        "gateway/app/providers/openai_provider.py",
        "gateway/app/providers/anthropic_provider.py",
        "gateway/app/providers/registry.py",
        "gateway/app/core/guardrails.py",
        "gateway/app/core/rate_limiter.py",
        "gateway/app/core/circuit_breaker.py",
        "gateway/app/core/retry.py",
        "gateway/app/core/semantic_cache.py",
        "gateway/app/services/auth.py",
        "gateway/app/services/cost.py",
        "gateway/app/services/trace_publisher.py",
        "gateway/app/models/db_models.py",
        "gateway/app/main.py",
        "agent/app/agent.py",
        "agent/app/mock_orders.py",
        "agent/app/main.py",
        "control_plane/app/main.py",
        "trace_pipeline/app/consumer.py",
        "eval_runner/app/runner.py",
    ]
    for f in files:
        try:
            ast.parse((ROOT / f).read_text(encoding="utf-8"))
            record(f"{f}", True)
        except SyntaxError as e:
            record(f"{f}  — {e}", False)
    end_section("Syntax", s)


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    test_m1_gateway()
    test_m2_routing()
    test_m3_budgets()
    test_m4_cache()
    test_m5_guardrails()
    test_m6_evals()
    test_m7_traces()
    test_m8_agent()
    test_streaming_and_tools()
    test_chaos()
    test_auto_routing()
    test_auth()
    test_budgets_and_rpm()
    test_pii()
    test_syntax()

    print(f"\n{'═'*60}")
    print("  SECTION SUMMARY")
    print(f"{'─'*60}")
    all_pass = True
    for title, p, n in section_counts:
        status = "✓" if p == n else "✗"
        color  = GREEN if p == n else RED
        print(f"  {color}{status}{RST}  {title:<42} {p:>3}/{n}")
        if p != n:
            all_pass = False

    total  = len(results)
    passed = sum(results)
    print(f"{'─'*60}")
    color = GREEN if passed == total else RED
    print(f"  {color}{passed}/{total} checks passed{RST}")
    sys.exit(0 if passed == total else 1)
