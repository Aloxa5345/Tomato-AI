"""
POST /v1/chat/completions  — OpenAI-compatible

Hot-path (synchronous, blocks until response is sent):
  1. Auth (Bearer key → team lookup)
  2. RPM check (Redis sliding window)
  3. Budget check (Postgres aggregate)
  4. PII redaction + blocked-topic check
  5. Semantic cache lookup (skip on tool requests)
  6. Provider routing with circuit breaker + fallback
  7. JSON-schema repair retry (optional, only if output_schema supplied)
  8. Usage record write (Postgres)
  9. Trace → Redis Stream  ← fire-and-forget, never blocks
 10. Return OpenAI-format response / SSE stream

Tomato metadata (provider, cost, cache_hit, fallback_used) is returned in
X-Tomato-* response headers so the OpenAI wire format is not polluted.
"""
import asyncio
import json
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ChatCompletionRequest, ChatCompletionResponse, Choice, Message, Usage
from app.core.guardrails import redact_messages, check_blocked_topics
from app.core.rate_limiter import check_rpm, check_budget
from app.core.semantic_cache import lookup as cache_lookup, store as cache_store
from app.database import get_db
from app.models.db_models import UsageRecord
from app.providers import get_registry
from app.redis_client import get_redis
from app.services.auth import authenticate
from app.services.cost import compute_cost_inr
from app.services.trace_publisher import fire_and_forget_trace

router = APIRouter()


def _bearer(authorization: str) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid Authorization header. Expected: Bearer <key>",
        )
    return authorization[7:]


def _tomato_headers(
    provider: str, model: str, cost_inr: float,
    latency_ms: int, cache_hit: bool, fallback_used: bool,
) -> dict:
    """Non-standard metadata returned as response headers, never in the body."""
    return {
        "X-Tomato-Provider": provider,
        "X-Tomato-Model": model,
        "X-Tomato-Cost-INR": str(round(cost_inr, 6)),
        "X-Tomato-Latency-Ms": str(latency_ms),
        "X-Tomato-Cache-Hit": "true" if cache_hit else "false",
        "X-Tomato-Fallback-Used": "true" if fallback_used else "false",
    }


@router.post("/v1/chat/completions")
async def chat_completions(
    body: ChatCompletionRequest,
    request: Request,
    authorization: str = Header(default=""),
    x_tomato_chaos: Optional[str] = Header(default=None, alias="x-tomato-chaos"),
    db: AsyncSession = Depends(get_db),
):
    start_ts = time.monotonic()
    request_id = f"chatcmpl-{uuid.uuid4().hex}"

    # ── 1. Auth ───────────────────────────────────────────────────────────────
    raw_key = _bearer(authorization)
    auth_result = await authenticate(db, raw_key)
    if auth_result is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    api_key_obj, team = auth_result

    # ── 2. RPM ────────────────────────────────────────────────────────────────
    redis = await get_redis()
    allowed, count = await check_rpm(redis, str(api_key_obj.id), api_key_obj.rpm_limit)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {count}/{api_key_obj.rpm_limit} rpm",
            headers={
                "Retry-After": "60",
                "X-RateLimit-Limit": str(api_key_obj.rpm_limit),
                "X-RateLimit-Remaining": "0",
            },
        )

    # ── 3. Budget ─────────────────────────────────────────────────────────────
    estimated_tokens = sum(len(str(m.content or "")) // 4 for m in body.messages) + 200
    budget_ok, reason = await check_budget(db, str(team.id), estimated_tokens)
    if not budget_ok:
        raise HTTPException(status_code=429, detail=f"Budget exceeded: {reason}")

    # ── 4. Guardrails ─────────────────────────────────────────────────────────
    messages_raw = [m.model_dump(exclude_none=True) for m in body.messages]
    full_text = " ".join(str(m.get("content", "")) for m in messages_raw)

    blocked = check_blocked_topics(full_text, team.blocked_topics or [])
    if blocked:
        raise HTTPException(
            status_code=400,
            detail=f"Request blocked: topic '{blocked}' is not allowed for this team",
        )

    messages_clean, _pii = redact_messages(messages_raw)

    # ── 5. Semantic cache ─────────────────────────────────────────────────────
    policy = body.routing_policy or team.routing_policy or "cheapest"

    cached_response = None
    if not body.tools:
        cached_response = await cache_lookup(db, str(team.id), messages_clean, body.model)

    if cached_response is not None:
        latency_ms = int((time.monotonic() - start_ts) * 1000)
        _emit_trace(redis, request_id, team, "cache", body.model,
                    0, 0, 0.0, latency_ms, True, False, policy, "success")

        headers = _tomato_headers("cache", body.model, 0.0, latency_ms, True, False)

        if body.stream:
            return StreamingResponse(
                _cached_sse(request_id, body.model, cached_response),
                media_type="text/event-stream",
                headers=headers,
            )

        return Response(
            content=ChatCompletionResponse(
                id=request_id,
                created=int(time.time()),
                model=body.model,
                choices=[Choice(message=Message(role="assistant", content=cached_response), finish_reason="stop")],
                usage=Usage(prompt_tokens=0, completion_tokens=0, total_tokens=0),
            ).model_dump_json(),
            media_type="application/json",
            headers=headers,
        )

    # ── 6. Provider routing ───────────────────────────────────────────────────
    chaos_fail: Optional[str] = None
    if x_tomato_chaos and x_tomato_chaos.startswith("fail-provider="):
        chaos_fail = x_tomato_chaos[len("fail-provider="):]

    registry = get_registry()

    if body.stream:
        return await _handle_stream(
            request_id, body, messages_clean, policy, chaos_fail,
            team, registry, redis, start_ts,
        )

    # ── Non-streaming ─────────────────────────────────────────────────────────
    result, provider_name, fallback_used = await registry.route_chat(
        messages=messages_clean,
        model=body.model,
        policy=policy,
        tools=body.tools,
        chaos_fail=chaos_fail,
    )

    # ── 7. JSON-schema repair retry ───────────────────────────────────────────
    if body.output_schema and result.content:
        from app.core.guardrails import validate_json_schema
        valid, err = validate_json_schema(result.content, body.output_schema)
        if not valid:
            repair_messages = messages_clean + [
                {"role": "assistant", "content": result.content},
                {"role": "user", "content": f"The previous response failed JSON validation: {err}. Return ONLY valid JSON."},
            ]
            result, provider_name, _ = await registry.route_chat(
                messages=repair_messages,
                model=body.model,
                policy=policy,
                chaos_fail=chaos_fail,
            )

    # ── 8. Usage record ───────────────────────────────────────────────────────
    cost_inr = compute_cost_inr(result.model, result.prompt_tokens, result.completion_tokens)
    latency_ms = int((time.monotonic() - start_ts) * 1000)

    db.add(UsageRecord(
        team_id=team.id,
        api_key_id=api_key_obj.id,
        provider=provider_name,
        model=result.model,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        total_tokens=result.total_tokens,
        cost_inr=cost_inr,
    ))
    await db.commit()

    # ── 9. Cache store + trace (background) ──────────────────────────────────
    if not body.tools and result.content:
        asyncio.create_task(
            cache_store(db, str(team.id), messages_clean, body.model,
                        result.content, body.cache_ttl)
        )
    _emit_trace(redis, request_id, team, provider_name, result.model,
                result.prompt_tokens, result.completion_tokens,
                cost_inr, latency_ms, False, fallback_used, policy, "success")

    # ── 10. Response ──────────────────────────────────────────────────────────
    if result.tool_calls:
        msg = Message(role="assistant", content=result.content or None, tool_calls=result.tool_calls)
    else:
        msg = Message(role="assistant", content=result.content)

    resp_body = ChatCompletionResponse(
        id=request_id,
        created=int(time.time()),
        model=result.model,
        choices=[Choice(message=msg, finish_reason=result.finish_reason)],
        usage=Usage(
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
        ),
    )

    return Response(
        content=resp_body.model_dump_json(),
        media_type="application/json",
        headers=_tomato_headers(provider_name, result.model, cost_inr,
                                latency_ms, False, fallback_used),
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _cached_sse(request_id: str, model: str, content: str):
    """Yield a single SSE chunk for a cache hit."""
    chunk = {
        "id": request_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "delta": {"role": "assistant", "content": content}, "finish_reason": None}],
    }
    yield f"data: {json.dumps(chunk)}\n\n"
    done_chunk = {
        "id": request_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }
    yield f"data: {json.dumps(done_chunk)}\n\n"
    yield "data: [DONE]\n\n"


async def _handle_stream(
    request_id, body, messages_clean, policy, chaos_fail,
    team, registry, redis, start_ts,
):
    gen, provider_name, fallback_used = await registry.route_stream(
        messages=messages_clean,
        model=body.model,
        policy=policy,
        tools=body.tools,
        chaos_fail=chaos_fail,
    )

    async def _streamer():
        try:
            async for chunk in gen:
                yield chunk
        finally:
            latency_ms = int((time.monotonic() - start_ts) * 1000)
            _emit_trace(redis, request_id, team, provider_name, body.model,
                        0, 0, 0.0, latency_ms, False, fallback_used, policy, "success")

    return StreamingResponse(
        _streamer(),
        media_type="text/event-stream",
        headers=_tomato_headers(provider_name, body.model, 0.0, 0, False, fallback_used),
    )


def _emit_trace(redis, request_id, team, provider, model,
                prompt_tokens, completion_tokens, cost_inr,
                latency_ms, cache_hit, fallback_used, policy, status):
    fire_and_forget_trace(redis, {
        "request_id": request_id,
        "team_id": str(team.id),
        "provider": provider,
        "model": model,
        "prompt_tokens": str(prompt_tokens),
        "completion_tokens": str(completion_tokens),
        "cost_inr": str(cost_inr),
        "latency_ms": str(latency_ms),
        "cache_hit": str(cache_hit).lower(),
        "fallback_used": str(fallback_used).lower(),
        "routing_policy": policy,
        "status": status,
    })
