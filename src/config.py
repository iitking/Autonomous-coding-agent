"""Application configuration loaded from environment variables."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM
    anthropic_api_key: str = Field(default="", env="ANTHROPIC_API_KEY")
    openai_api_key: str = Field(default="", env="OPENAI_API_KEY")
    default_llm_model: str = Field(default="claude-3-5-sonnet-20241022", env="DEFAULT_LLM_MODEL")
    fast_llm_model: str = Field(default="claude-3-haiku-20240307", env="FAST_LLM_MODEL")
    max_tokens: int = Field(default=4096, env="MAX_TOKENS")
    llm_temperature: float = Field(default=0.0, env="LLM_TEMPERATURE")

    # GitHub
    github_token: str = Field(default="", env="GITHUB_TOKEN")
    github_app_id: str = Field(default="", env="GITHUB_APP_ID")

    # Database
    postgres_url: str = Field(
        default="postgresql://agent:agent_pass@localhost:5432/agent_db",
        env="POSTGRES_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", env="REDIS_URL")
    qdrant_url: str = Field(default="http://localhost:6333", env="QDRANT_URL")

    # Agent limits
    max_steps: int = Field(default=40, env="MAX_STEPS")
    max_retries: int = Field(default=3, env="MAX_RETRIES")
    max_cost_usd: float = Field(default=5.0, env="MAX_COST_USD")
    max_time_seconds: int = Field(default=1800, env="MAX_TIME_SECONDS")

    # Sandbox
    docker_sandbox_image: str = Field(default="python:3.11-slim", env="DOCKER_SANDBOX_IMAGE")
    sandbox_timeout: int = Field(default=120, env="SANDBOX_TIMEOUT")
    sandbox_memory_limit: str = Field(default="2g", env="SANDBOX_MEMORY_LIMIT")
    sandbox_cpu_limit: int = Field(default=2, env="SANDBOX_CPU_LIMIT")

    # Observability
    langfuse_public_key: str = Field(default="", env="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str = Field(default="", env="LANGFUSE_SECRET_KEY")
    langfuse_host: str = Field(default="https://cloud.langfuse.com", env="LANGFUSE_HOST")
    langsmith_api_key: str = Field(default="", env="LANGSMITH_API_KEY")
    langsmith_project: str = Field(default="autonomous-coding-agent", env="LANGSMITH_PROJECT")

    # API
    api_host: str = Field(default="0.0.0.0", env="API_HOST")
    api_port: int = Field(default=8000, env="API_PORT")
    secret_key: str = Field(default="change_me_in_production", env="SECRET_KEY")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
