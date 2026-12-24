"""
OpenAI provider adapter.

Error mapping:
  openai.RateLimitError       → ProviderRateLimitError  (retryable, 429)
  openai.APIStatusError 5xx   → ProviderServerError     (retryable)
  openai.APITimeoutError      → asyncio.TimeoutError    (retryable)
  openai.APIConnectionError   → ProviderServerError     (retryable)
  openai.AuthenticationError  → non-retryable (bad key)
  openai.BadRequestError      → non-retryable (client error)
"""
import asyncio
import json
import uuid
from typing import AsyncIterator, Optional

import openai
from openai import AsyncOpenAI

from app.config import settings
from app.core.retry import ProviderRateLimitError, ProviderServerError
from .base import BaseProvider, ProviderResponse


def _map_openai_error(exc: Exception) -> Exception:
    """Convert openai SDK exceptions to our typed errors."""
    if isinstance(exc, openai.RateLimitError):
        return ProviderRateLimitError(429, str(exc))
    if isinstance(exc, openai.APITimeoutError):
        return asyncio.TimeoutError(str(exc))
    if isinstance(exc, openai.APIConnectionError):
        return ProviderServerError(503, str(exc))
    if isinstance(exc, openai.APIStatusError):
        if exc.status_code >= 500:
            return ProviderServerError(exc.status_code, str(exc))
    return exc  # non-retryable: propagate as-is


class OpenAIProvider(BaseProvider):
    name = "openai"
    models = ["gpt-4o-mini", "gpt-4o", "gpt-3.5-turbo", "gpt-4-turbo"]
    cost_weight = 1.0
    latency_weight = 1.0
    quality_weight = 2.0

    def __init__(self):
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)

    def _default_model(self) -> str:
        return "gpt-4o-mini"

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
        params: dict = {"model": m, "messages": messages}
        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"

        try:
            resp = await self._client.chat.completions.create(**params)
        except Exception as e:
            raise _map_openai_error(e) from e

        choice = resp.choices[0]
        content = choice.message.content or ""
        tool_calls = None
        if choice.message.tool_calls:
            tool_calls = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in choice.message.tool_calls
            ]

        return ProviderResponse(
            content=content,
            model=m,
            provider=self.name,
            prompt_tokens=resp.usage.prompt_tokens,
            completion_tokens=resp.usage.completion_tokens,
            total_tokens=resp.usage.total_tokens,
            tool_calls=tool_calls,
            finish_reason=choice.finish_reason or "stop",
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
        params: dict = {"model": m, "messages": messages, "stream": True}
        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"

        req_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"

        try:
            stream = await self._client.chat.completions.create(**params)
        except Exception as e:
            raise _map_openai_error(e) from e

        try:
            async for chunk in stream:
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                delta = choice.delta
                finish_reason = choice.finish_reason
                delta_dict: dict = {}

                if delta.content:
                    delta_dict["content"] = delta.content
                if delta.tool_calls:
                    delta_dict["tool_calls"] = [
                        {
                            "index": tc.index,
                            "id": tc.id or "",
                            "type": "function",
                            "function": {
                                "name": tc.function.name or "" if tc.function else "",
                                "arguments": tc.function.arguments or "" if tc.function else "",
                            },
                        }
                        for tc in delta.tool_calls
                    ]

                if delta_dict or finish_reason:
                    payload = {
                        "id": chunk.id or req_id,
                        "object": "chat.completion.chunk",
                        "created": chunk.created or 0,
                        "model": m,
                        "choices": [
                            {
                                "index": 0,
                                "delta": delta_dict,
                                "finish_reason": finish_reason,
                                "logprobs": None,
                            }
                        ],
                    }
                    yield f"data: {json.dumps(payload)}\n\n"
                    if finish_reason:
                        yield "data: [DONE]\n\n"
                        return
        except Exception as e:
            raise _map_openai_error(e) from e
