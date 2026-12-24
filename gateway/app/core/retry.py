"""
Retry + exponential backoff for provider calls.

Policy
------
  - Up to MAX_RETRIES attempts per provider before marking failure and moving on.
  - Retryable conditions:
      HTTP 429  (rate limited by provider)  → back off, retry same provider
      HTTP 5xx  (provider error)            → back off, retry same provider
      asyncio.TimeoutError                  → back off, retry same provider
      httpx.TimeoutException                → back off, retry same provider
  - Non-retryable (propagate immediately):
      HTTP 4xx except 429                   → don't retry; it's a client error
      Any other exception                   → surface to caller

Backoff: delay = BASE_DELAY * 2^(attempt) with jitter, capped at MAX_DELAY.

Chaos injection note: chaos failures raise ProviderChaosError which is NOT
retried on the same provider — the caller skips that provider entirely and
falls back to the next one, so the circuit breaker is never dirtied by chaos.
"""
import asyncio
import random
import time
from typing import Callable, Awaitable, TypeVar

T = TypeVar("T")

MAX_RETRIES   = 2       # attempts per provider before giving up on it
BASE_DELAY    = 0.3     # seconds
MAX_DELAY     = 4.0     # seconds cap
CALL_TIMEOUT  = 30.0    # seconds per single provider call


class ProviderChaosError(Exception):
    """Raised when X-Tomato-Chaos forces a provider to appear failed."""


class ProviderHTTPError(Exception):
    """Raised when a provider returns a retryable HTTP error status."""
    def __init__(self, status_code: int, message: str = ""):
        self.status_code = status_code
        super().__init__(f"HTTP {status_code}: {message}")


class ProviderRateLimitError(ProviderHTTPError):
    """429 from provider — back off and retry."""


class ProviderServerError(ProviderHTTPError):
    """5xx from provider — back off and retry."""


def _is_retryable(exc: Exception) -> bool:
    return isinstance(exc, (
        ProviderRateLimitError,
        ProviderServerError,
        asyncio.TimeoutError,
    ))


def _backoff(attempt: int) -> float:
    """Exponential backoff with ±25% jitter."""
    delay = min(BASE_DELAY * (2 ** attempt), MAX_DELAY)
    jitter = delay * 0.25 * (2 * random.random() - 1)
    return max(0.0, delay + jitter)


async def call_with_retry(fn: Callable[[], Awaitable[T]]) -> T:
    """
    Call fn() with retry + exponential backoff.
    Returns the result, or raises the last exception if all retries exhausted.
    """
    last_exc: Exception = RuntimeError("No attempts made")

    for attempt in range(MAX_RETRIES + 1):
        try:
            # Enforce per-call timeout
            result = await asyncio.wait_for(fn(), timeout=CALL_TIMEOUT)
            return result
        except ProviderChaosError:
            raise  # never retry chaos — caller handles it
        except Exception as exc:
            last_exc = exc
            if not _is_retryable(exc):
                raise  # non-retryable — propagate immediately
            if attempt < MAX_RETRIES:
                delay = _backoff(attempt)
                await asyncio.sleep(delay)

    raise last_exc
