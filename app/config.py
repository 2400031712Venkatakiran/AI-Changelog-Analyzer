"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for GitHub, Gemini, and HTTP behaviour."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    gemini_api_key: str | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    github_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GITHUB_TOKEN", "GITHUB_API_KEY"),
    )
    llm_model: str = Field(default="gemini-2.5-flash", validation_alias="LLM_MODEL")
    llm_temperature: float = Field(default=0.5, validation_alias="LLM_TEMPERATURE")
    llm_timeout_ms: int = Field(default=60_000, validation_alias="LLM_TIMEOUT_MS")
    github_commit_limit: int = Field(default=10, validation_alias="GITHUB_COMMIT_LIMIT")
    github_timeout_seconds: int = Field(
        default=15,
        validation_alias="GITHUB_TIMEOUT_SECONDS",
    )
    context_token_budget: int = Field(
        default=12_000,
        ge=256,
        validation_alias="CONTEXT_TOKEN_BUDGET",
    )
    context_max_diff_chars: int = Field(
        default=6_000,
        ge=1,
        validation_alias="CONTEXT_MAX_DIFF_CHARS",
    )
    context_filter_generated: bool = Field(
        default=True,
        validation_alias="CONTEXT_FILTER_GENERATED",
    )
    context_filter_lock_files: bool = Field(
        default=True,
        validation_alias="CONTEXT_FILTER_LOCK_FILES",
    )
    context_filter_binary: bool = Field(
        default=True,
        validation_alias="CONTEXT_FILTER_BINARY",
    )
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    @field_validator("gemini_api_key", "github_token", mode="before")
    @classmethod
    def empty_string_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("llm_model")
    @classmethod
    def model_must_be_set(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("LLM_MODEL must be a non-empty Gemini model id")
        return cleaned


@lru_cache
def get_settings() -> Settings:
    """Return a process-wide Settings instance."""

    return Settings()
