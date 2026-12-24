"""
Anthropic provider adapter.

Error mapping:
  anthropic.RateLimitError    → ProviderRateLimitError  (retryable, 429)
  anthropic.APIStatusError 5xx→ ProviderServerError     (retryable)
  anthropic.APIConnectionError→ ProviderServerError     (retryable)
  anthropic.APITimeoutError   → asyncio.TimeoutError    (retryable)
  anthropic.AuthenticationError → non-retryable
"""
import asyncio
import json
import uuid
from typing import AsyncIterator, Optional

import anthropic as ant

from app.config import settings
from app.core.retry import ProviderRateLimitError, ProviderServerError
from .base import BaseProvider, ProviderResponse


def _map_anthropic_error(exc: Exception) -> Exception:
    if isinstance(exc, ant.RateLimitError):
        return ProviderRateLimitError(429, str(exc))
    if isinstance(exc, ant.APITimeoutError):
        return asyncio.TimeoutError(str(exc))
    if isinstance(exc, ant.APIConnectionError):
        return ProviderServerError(503, str(exc))
    if isinstance(exc, ant.APIStatusError):
        if exc.status_code >= 500:
            return ProviderServerError(exc.status_code, str(exc))
    return exc


def _split_system(messages: list[dict]) -> tuple[Optional[str], list[dict]]:
    system = None
    conv = []
    for m in messages:
        if m.get("role") == "system":
            system = m.get("content", "")
        else:
            conv.append(m)
    return system, conv


def _map_tools(tools: list[dict]) -> list[dict]:
    result = []
    for t in tools:
        fn = t.get("function", {})
        result.append({
            "name": fn.get("name", ""),
            "description": fn.get("description", ""),
            "input_schema": fn.get("parameters", {"type": "object", "properties": {}}),
        })
    return result


class AnthropicProvider(BaseProvider):
    name = "anthropic"
    models = [
        "claude-3-5-sonnet-20241022",
        "claude-3-haiku-20240307",
        "claude-3-opus-20240229",
        "claude-3-5-haiku-20241022",
    ]
    cost_weight = 1.5
    latency_weight = 1.2
    quality_weight = 2.5

    def __init__(self):
        self._client = ant.AsyncAnthropic(api_key=settings.anthropic_api_key)

    def _default_model(self) -> str:
        return "claude-3-haiku-20240307"

    def _resolve(self, model: str) -> str:
        return model if model in self.models else self._default_model()

    # ── Non-streaming ─────────────────────────────────────────────────────────
    async def chat(
        self,
        messages: list[dict],
        model: str,
        stream: bool = False,
        tools: Optional[list] = None,
        **kwargs,
    ) -> ProviderResponse:
        m = self._resolve(model)
        system, conv = _split_system(messages)
        params: dict = {"model": m, "messages": conv, "max_tokens": 4096}
        if system:
            params["system"] = system
        if tools:
            params["tools"] = _map_tools(tools)

        try:
            resp = await self._client.messages.create(**params)
        except Exception as e:
            raise _map_anthropic_error(e) from e

        content = ""
        tool_calls = None
        for block in resp.content:
            if block.type == "text":
                content = block.text
            elif block.type == "tool_use":
                tool_calls = tool_calls or []
                tool_calls.append({
                    "id": block.id,
                    "type": "function",
                    "function": {
                        "name": block.name,
                        "arguments": json.dumps(block.input),
                    },
                })

        return ProviderResponse(
            content=content,
            model=m,
            provider=self.name,
            prompt_tokens=resp.usage.input_tokens,
            completion_tokens=resp.usage.output_tokens,
            total_tokens=resp.usage.input_tokens + resp.usage.output_tokens,
            tool_calls=tool_calls,
            finish_reason=resp.stop_reason or "stop",
        )

    # ── Streaming ─────────────────────────────────────────────────────────────
    async def stream_chat(
        self,
        messages: list[dict],
        model: str,
        tools: Optional[list] = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        m = self._resolve(model)
        system, conv = _split_system(messages)
        params: dict = {"model": m, "messages": conv, "max_tokens": 4096}
        if system:
            params["system"] = system
        if tools:
            params["tools"] = _map_tools(tools)

        req_id = f"ant-{uuid.uuid4().hex[:12]}"

        try:
            async with self._client.messages.stream(**params) as stream:
                async for event in stream:
                    etype = getattr(event, "type", None)

                    if etype == "content_block_delta":
                        delta = getattr(event, "delta", None)
                        text = getattr(delta, "text", None) if delta else None
                        if text:
                            payload = {
                                "id": req_id,
                                "object": "chat.completion.chunk",
                                "created": 0,
                                "model": m,
                                "choices": [
                                    {"index": 0, "delta": {"content": text},
                                     "finish_reason": None, "logprobs": None}
                                ],
                            }
                            yield f"data: {json.dumps(payload)}\n\n"

                    elif etype in ("message_delta", "message_stop"):
                        done_payload = {
                            "id": req_id,
                            "object": "chat.completion.chunk",
                            "created": 0,
                            "model": m,
                            "choices": [
                                {"index": 0, "delta": {},
                                 "finish_reason": "stop", "logprobs": None}
                            ],
                        }
                        yield f"data: {json.dumps(done_payload)}\n\n"
                        yield "data: [DONE]\n\n"
                        return
        except Exception as e:
            raise _map_anthropic_error(e) from e
