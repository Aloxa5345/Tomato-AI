from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Providers
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    # Embedding
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"

    # App
    secret_key: str = "change-me"
    admin_api_key: str = "tomato-admin-secret"

    # Infra
    database_url: str = "postgresql+asyncpg://tomato:tomatosecret@localhost:5432/tomatoai"
    redis_url: str = "redis://localhost:6379/0"

    # Eval mode (enables /api/eval/* test hooks)
    eval_mode: bool = False

    # Gateway self-URL (used by eval runner)
    gateway_url: str = "http://localhost:8000"

    # Costs (INR per 1k tokens)
    inr_per_1k_input_tokens: float = 0.083
    inr_per_1k_output_tokens: float = 0.083

    # Circuit breaker thresholds
    cb_failure_threshold: int = 5
    cb_recovery_timeout_secs: int = 30
    cb_half_open_max_calls: int = 1

    # Retry + backoff (per provider, before fallback)
    provider_max_retries: int = 2
    provider_base_delay_secs: float = 0.3
    provider_max_delay_secs: float = 4.0
    provider_call_timeout_secs: float = 30.0

    # Semantic cache
    cache_similarity_threshold: float = 0.92
    cache_ttl_seconds: int = 3600

    # Rate limit window
    rpm_window_seconds: int = 60

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
