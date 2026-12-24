"""
In-memory circuit breaker per provider.

States
------
closed    — normal operation; all calls allowed
open      — provider is failing; calls rejected immediately (fast-fail)
half_open — one probe call allowed after cooldown to test recovery

Transitions
-----------
closed    → open       : failure_count >= CB_FAILURE_THRESHOLD
open      → half_open  : CB_RECOVERY_TIMEOUT_SECS elapsed since opened_at
half_open → closed     : probe succeeds  (record_success)
half_open → open       : probe fails     (record_failure)

Design: in-process asyncio.Lock per provider — no cross-process shared state
needed because all gateway workers share the same process in our deployment.
For multi-process deployments, promote to Redis-backed state.
"""
import asyncio
import time
from dataclasses import dataclass, field
from typing import Dict
from app.config import settings


@dataclass
class BreakerState:
    state: str = "closed"
    failure_count: int = 0
    last_failure_ts: float = 0.0
    opened_at_ts: float = 0.0
    half_open_in_flight: bool = False
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)


_breakers: Dict[str, BreakerState] = {}


def _get(provider: str) -> BreakerState:
    if provider not in _breakers:
        _breakers[provider] = BreakerState()
    return _breakers[provider]


async def is_available(provider: str) -> bool:
    """
    Return True if this provider's circuit allows a call.

    closed    → True always
    open      → True only once CB_RECOVERY_TIMEOUT_SECS elapsed (transitions to half_open)
    half_open → True only if no probe is currently in flight
    """
    b = _get(provider)
    async with b._lock:
        now = time.monotonic()
        if b.state == "closed":
            return True
        if b.state == "open":
            if now - b.opened_at_ts >= settings.cb_recovery_timeout_secs:
                b.state = "half_open"
                b.half_open_in_flight = False
                return True
            return False
        if b.state == "half_open":
            if not b.half_open_in_flight:
                b.half_open_in_flight = True
                return True
            return False
    return False


async def record_success(provider: str) -> None:
    """Probe or normal call succeeded — close the circuit."""
    b = _get(provider)
    async with b._lock:
        b.state = "closed"
        b.failure_count = 0
        b.half_open_in_flight = False


async def record_failure(provider: str) -> None:
    """
    A call failed.
    - In closed state: increment counter; open if threshold reached.
    - In half_open state: re-open immediately (probe failed).
    """
    b = _get(provider)
    async with b._lock:
        now = time.monotonic()
        b.failure_count += 1
        b.last_failure_ts = now
        b.half_open_in_flight = False
        if b.state == "half_open" or b.failure_count >= settings.cb_failure_threshold:
            b.state = "open"
            b.opened_at_ts = now


async def reset(provider: str) -> None:
    """Force-close the circuit (used in tests / admin ops)."""
    b = _get(provider)
    async with b._lock:
        b.state = "closed"
        b.failure_count = 0
        b.half_open_in_flight = False


def get_all_states() -> Dict[str, dict]:
    return {
        p: {
            "state": s.state,
            "failure_count": s.failure_count,
        }
        for p, s in _breakers.items()
    }
