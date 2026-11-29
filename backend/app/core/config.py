"""Application settings loaded from environment variables."""

from datetime import date
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the AlphaSignal agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # OpenAI
    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    openai_temperature: float | None = None

    # LangSmith
    langchain_tracing_v2: bool = True
    langchain_api_key: str | None = None
    langchain_project: str = "ai-watch-alphasignal"
    langchain_endpoint: str = "https://api.smith.langchain.com"
    langsmith_summarizer_prompt: str = "alphasignal-newsletter-summarizer:prod"
    app_env: Literal["dev", "prod"] = "prod"

    # AlphaSignal
    alphasignal_base_url: str = "https://alphasignal.ai"
    alphasignal_archive_url: str = "https://alphasignal.ai/archive"
    alphasignal_archive_limit: int = Field(default=10, ge=1, le=100)
    alphasignal_start_date: date | None = None

    @field_validator("alphasignal_start_date", mode="before")
    @classmethod
    def empty_start_date_to_none(cls, value: object) -> object:
        """Treat unset or blank ALPHASIGNAL_START_DATE as no cutoff."""
        if value is None or value == "":
            return None
        return value

    # Database
    database_url: str = "sqlite:////data/ai_watch.db"

    # Email (Resend)
    resend_api_key: str
    email_from: str
    email_to: str


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
