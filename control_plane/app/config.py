from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://tomato:tomatosecret@localhost:5432/tomatoai"
    redis_url: str = "redis://localhost:6379/0"
    admin_api_key: str = "tomato-admin-secret"
    secret_key: str = "change-me"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
