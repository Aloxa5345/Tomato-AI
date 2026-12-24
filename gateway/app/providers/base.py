from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator, Optional


@dataclass
class ProviderResponse:
    content: str
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    tool_calls: Optional[list] = None
    finish_reason: str = "stop"


class BaseProvider(ABC):
    name: str = ""
    # Models this provider can serve; ordered by cost (cheapest first)
    models: list[str] = []
    # Approximate cost weights for routing (lower = cheaper)
    cost_weight: float = 1.0
    # Approximate latency weight (lower = faster)
    latency_weight: float = 1.0
    # Quality weight (higher = better)
    quality_weight: float = 1.0

    @abstractmethod
    async def chat(
        self,
        messages: list[dict],
        model: str,
        stream: bool = False,
        tools: Optional[list] = None,
        **kwargs,
    ) -> ProviderResponse:
        ...

    @abstractmethod
    async def stream_chat(
        self,
        messages: list[dict],
        model: str,
        tools: Optional[list] = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        ...
