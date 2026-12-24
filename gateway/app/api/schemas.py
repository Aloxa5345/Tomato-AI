from pydantic import BaseModel
from typing import Optional, Any


# ── Request ───────────────────────────────────────────────────────────────────

class Message(BaseModel):
    role: str
    content: Optional[Any] = None
    name: Optional[str] = None
    tool_calls: Optional[list] = None
    tool_call_id: Optional[str] = None


class ChatCompletionRequest(BaseModel):
    model: str = "auto"
    messages: list[Message]
    stream: bool = False
    tools: Optional[list] = None
    tool_choice: Optional[Any] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    # Tomato-specific extensions (ignored by standard clients)
    output_schema: Optional[dict] = None   # JSON schema for output validation
    cache_ttl: Optional[int] = None        # override cache TTL seconds
    routing_policy: Optional[str] = None   # override team routing policy


# ── Response — strict OpenAI wire format ──────────────────────────────────────
# Extra Tomato metadata is returned in X-Tomato-* response headers so that
# standard OpenAI clients never see unexpected fields.

class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class Choice(BaseModel):
    index: int = 0
    message: Message
    finish_reason: Optional[str] = "stop"
    logprobs: Optional[Any] = None


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int = 0
    model: str
    choices: list[Choice]
    usage: Usage
    system_fingerprint: Optional[str] = None
