"""
Provider registry — routing, fallback, retries, circuit breaker.

Request flow per provider attempt
──────────────────────────────────
1. Skip if provider.name == chaos_fail  (request-scoped, never touches CB)
2. Skip if circuit is open              (fast-fail, no network call)
3. call_with_retry(provider.chat)       (up to MAX_RETRIES with backoff)
     ├─ 429 / 5xx / timeout → retry same provider with backoff
     └─ other exception     → non-retryable, fall through to next provider
4. On final failure after retries → record_failure, try next provider

Routing policies
────────────────
  cheapest      lowest cost_weight    (default)
  fastest       lowest latency_weight
  best_quality  highest quality_weight
  auto          alias for cheapest

Chaos injection
───────────────
X-Tomato-Chaos: fail-provider=<name> raises ProviderChaosError for that
provider on that request only.  ProviderChaosError is never counted against
the circuit breaker so the chaos test never permanently degrades the platform.
"""
import asyncio
from typing import Optional, AsyncIterator

from app.core import circuit_breaker
from app.core.retry import call_with_retry, ProviderChaosError
from app.config import settings
from .base import BaseProvider, ProviderResponse
from .openai_provider import OpenAIProvider
from .anthropic_provider import AnthropicProvider


class ProviderRegistry:
    def __init__(self):
        self._providers: dict[str, BaseProvider] = {}

    def register(self, provider: BaseProvider):
        self._providers[provider.name] = provider

    def names(self) -> list[str]:
        return list(self._providers.keys())

    def get(self, name: str) -> Optional[BaseProvider]:
        return self._providers.get(name)

    # ── Routing policy sort ───────────────────────────────────────────────────
    def _rank(self, policy: str) -> list[BaseProvider]:
        providers = list(self._providers.values())
        if policy in ("cheapest", "auto"):
            return sorted(providers, key=lambda p: p.cost_weight)
        if policy == "fastest":
            return sorted(providers, key=lambda p: p.latency_weight)
        if policy == "best_quality":
            return sorted(providers, key=lambda p: -p.quality_weight)
        return providers

    def _resolve_model(self, model: str, provider: BaseProvider) -> str:
        """Unknown / 'auto' model → use provider's default."""
        if model in provider.models:
            return model
        return provider.models[0] if provider.models else model

    # ── Non-streaming route ───────────────────────────────────────────────────
    async def route_chat(
        self,
        messages: list[dict],
        model: str,
        policy: str,
        tools: Optional[list] = None,
        chaos_fail: Optional[str] = None,
        **kwargs,
    ) -> tuple[ProviderResponse, str, bool]:
        """
        Returns (ProviderResponse, provider_name, fallback_used).
        Raises RuntimeError if all providers are exhausted.
        """
        ordered = self._rank(policy)
        last_error: Exception = RuntimeError("No providers available")
        tried: list[str] = []

        for provider in ordered:
            # ── chaos injection (request-scoped, no CB impact) ──────────────
            if provider.name == chaos_fail:
                last_error = ProviderChaosError(
                    f"chaos: {provider.name} forced to fail for this request"
                )
                continue

            # ── circuit breaker ──────────────────────────────────────────────
            if not await circuit_breaker.is_available(provider.name):
                continue

            resolved = self._resolve_model(model, provider)
            tried.append(provider.name)

            try:
                resp = await call_with_retry(
                    lambda p=provider, m=resolved: p.chat(
                        messages=messages,
                        model=m,
                        stream=False,
                        tools=tools,
                        **kwargs,
                    )
                )
                await circuit_breaker.record_success(provider.name)
                return resp, provider.name, len(tried) > 1

            except ProviderChaosError:
                raise  # should not reach here but guard anyway

            except Exception as exc:
                # Retries exhausted on this provider — count as failure
                await circuit_breaker.record_failure(provider.name)
                last_error = exc
                continue

        raise RuntimeError(
            f"All providers exhausted. Tried: {tried}. "
            f"Last error: {last_error}"
        )

    # ── Streaming route ───────────────────────────────────────────────────────
    async def route_stream(
        self,
        messages: list[dict],
        model: str,
        policy: str,
        tools: Optional[list] = None,
        chaos_fail: Optional[str] = None,
        **kwargs,
    ) -> tuple[AsyncIterator[str], str, bool]:
        """
        Returns (async_generator, provider_name, fallback_used).

        For streaming we cannot retry mid-stream (chunks already sent to client),
        so retries happen only during stream initialisation.  Once the first
        chunk is yielded the stream is committed to that provider.
        """
        ordered = self._rank(policy)
        last_error: Exception = RuntimeError("No providers available")
        tried: list[str] = []

        for provider in ordered:
            if provider.name == chaos_fail:
                last_error = ProviderChaosError(
                    f"chaos: {provider.name} forced to fail"
                )
                continue

            if not await circuit_breaker.is_available(provider.name):
                continue

            resolved = self._resolve_model(model, provider)
            tried.append(provider.name)

            try:
                # Wrap in a CB-recording generator
                gen = _stream_wrapper(
                    provider.stream_chat(
                        messages=messages,
                        model=resolved,
                        tools=tools,
                        **kwargs,
                    ),
                    provider.name,
                )
                return gen, provider.name, len(tried) > 1

            except Exception as exc:
                await circuit_breaker.record_failure(provider.name)
                last_error = exc
                continue

        raise RuntimeError(
            f"All providers exhausted (stream). Tried: {tried}. "
            f"Last error: {last_error}"
        )


async def _stream_wrapper(gen: AsyncIterator[str], provider_name: str):
    """
    Async generator that proxies chunks from gen.
    Records CB success on clean completion, failure on exception.
    """
    try:
        async for chunk in gen:
            yield chunk
        await circuit_breaker.record_success(provider_name)
    except Exception:
        await circuit_breaker.record_failure(provider_name)
        raise


# ── Singleton registry ────────────────────────────────────────────────────────
_registry: Optional[ProviderRegistry] = None


def get_registry() -> ProviderRegistry:
    global _registry
    if _registry is None:
        _registry = ProviderRegistry()
        if settings.openai_api_key and settings.openai_api_key not in ("", "your-openai-key-here"):
            _registry.register(OpenAIProvider())
        if settings.anthropic_api_key and settings.anthropic_api_key not in ("", "your-anthropic-key-here"):
            _registry.register(AnthropicProvider())
    return _registry
