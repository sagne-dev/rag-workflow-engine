"""Typed application settings, validated once at startup."""

import base64
import binascii
from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import (
    Field,
    HttpUrl,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    TypeAdapter,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root when running from a checkout. In the container the file is
# absent and settings come only from real environment variables.
_ENV_FILE = Path(__file__).resolve().parents[2].parent.parent / ".env"
_PLACEHOLDER = "change_me"


def _decode_key(value: SecretStr) -> bytes:
    return base64.b64decode(value.get_secret_value().encode(), validate=True)


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class _EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore", hide_input_in_errors=True)


class Settings(_EnvSettings):
    """Settings for the API and worker processes.

    Connection URLs are `SecretStr` because they embed passwords.
    """

    app_env: Environment = Environment.DEVELOPMENT
    app_name: str = "rag-workflow-engine"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    web_origin: str = "http://localhost:3000"
    database_url: SecretStr
    redis_url: SecretStr
    auth_issuer_url: str
    auth_audience: str = Field(min_length=1)
    auth_jwks_url: str
    # `fake` needs no key and understands no meaning: development and tests only.
    embedding_provider: Literal["fake", "openai", "gemini"] = "fake"
    chat_provider: Literal["fake", "openai", "anthropic", "gemini"] = "fake"
    # Unset means the provider's default; Anthropic has none, so it must be chosen.
    chat_model: str | None = None
    chat_effort: Literal["low", "medium", "high"] = "medium"
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    # On Gemini's free plan Google may use and read what is sent. Production needs a yes.
    gemini_allowed_in_production: bool = False
    local_storage_path: Path = Path(".data/uploads")
    max_upload_size_mb: int = Field(20, ge=1, le=100)
    max_pdf_pages: int = Field(500, ge=1)
    max_documents_per_tenant: int = Field(1000, ge=1)
    max_storage_mb_per_tenant: int = Field(1000, ge=1)
    uploads_per_minute_per_user: int = Field(20, ge=1)
    uploads_per_minute_per_tenant: int = Field(60, ge=1)
    max_question_chars: int = Field(2000, ge=1, le=10_000)
    searches_per_minute_per_user: int = Field(30, ge=1)
    questions_per_minute_per_user: int = Field(10, ge=1)
    questions_per_day_per_tenant: int = Field(500, ge=1)
    requests_per_minute_per_user: int = Field(10, ge=1)
    # Dollars for each month. Unset means 5, and in production nothing: there, the operator
    # decides which organizations may spend money (`python -m app.commands.budgets`).
    default_monthly_budget_usd: Decimal | None = Field(None, ge=0, le=100_000)
    # For all organizations together. Unset means no such limit; production needs one.
    total_monthly_budget_usd: Decimal | None = Field(None, ge=0, le=100_000)
    # Where to send metrics, and the access token as `name=value`. Unset sends nothing.
    otel_exporter_otlp_endpoint: str | None = None
    otel_exporter_otlp_headers: SecretStr | None = None
    # Offers a practice connection that sends nothing: development and tests only.
    fake_tickets_enabled: bool = False
    # Encrypts the tokens of connections: 32 random bytes as base64. Without it, only
    # practice connections are possible. Changing it makes stored tokens unreadable.
    integration_encryption_key: SecretStr | None = None

    @field_validator("database_url")
    @classmethod
    def _check_database_url(cls, value: SecretStr) -> SecretStr:
        TypeAdapter(PostgresDsn).validate_python(value.get_secret_value())
        return value

    @field_validator("redis_url")
    @classmethod
    def _check_redis_url(cls, value: SecretStr) -> SecretStr:
        TypeAdapter(RedisDsn).validate_python(value.get_secret_value())
        return value

    @field_validator("web_origin")
    @classmethod
    def _check_web_origin(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("WEB_ORIGIN must be one explicit http(s) origin")
        return value.rstrip("/")

    @field_validator("auth_issuer_url", "auth_jwks_url", "otel_exporter_otlp_endpoint")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is not None:
            TypeAdapter(HttpUrl).validate_python(value)
        return value  # Unchanged: the issuer must match the token claim exactly.

    @field_validator(
        "openai_api_key",
        "anthropic_api_key",
        "gemini_api_key",
        "chat_model",
        "integration_encryption_key",
        "default_monthly_budget_usd",
        "total_monthly_budget_usd",
        "otel_exporter_otlp_endpoint",
        "otel_exporter_otlp_headers",
        mode="before",
    )
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("integration_encryption_key")
    @classmethod
    def _check_encryption_key(cls, value: SecretStr | None) -> SecretStr | None:
        try:
            is_valid = value is None or len(_decode_key(value)) == 32
        except binascii.Error:
            is_valid = False
        if not is_valid:
            raise ValueError("INTEGRATION_ENCRYPTION_KEY must be 32 bytes as base64")
        return value

    @property
    def integration_key(self) -> bytes | None:
        key = self.integration_encryption_key
        return _decode_key(key) if key else None

    @property
    def tenant_budget_usd(self) -> Decimal:
        if self.default_monthly_budget_usd is not None:
            return self.default_monthly_budget_usd
        return Decimal(0 if self.app_env is Environment.PRODUCTION else 5)

    @property
    def _uses_gemini(self) -> bool:
        return "gemini" in (self.embedding_provider, self.chat_provider)

    @model_validator(mode="after")
    def _require_provider_key(self) -> Self:
        if self.embedding_provider == "openai" and self.openai_api_key is None:
            raise ValueError("EMBEDDING_PROVIDER=openai needs OPENAI_API_KEY")
        if self.chat_provider == "openai" and self.openai_api_key is None:
            raise ValueError("CHAT_PROVIDER=openai needs OPENAI_API_KEY")
        if self.chat_provider == "anthropic" and not (self.anthropic_api_key and self.chat_model):
            raise ValueError("CHAT_PROVIDER=anthropic needs ANTHROPIC_API_KEY and CHAT_MODEL")
        if self._uses_gemini and self.gemini_api_key is None:
            raise ValueError("EMBEDDING_PROVIDER or CHAT_PROVIDER=gemini needs GEMINI_API_KEY")
        return self

    @model_validator(mode="after")
    def _reject_unsafe_production(self) -> Self:
        if self.app_env is not Environment.PRODUCTION:
            return self
        problems = []
        if not self.web_origin.startswith("https://"):
            problems.append("WEB_ORIGIN must use https")
        for name in ("auth_issuer_url", "auth_jwks_url", "otel_exporter_otlp_endpoint"):
            if not (getattr(self, name) or "https://").startswith("https://"):
                problems.append(f"{name.upper()} must use https")
        if _PLACEHOLDER in self.database_url.get_secret_value():
            problems.append("DATABASE_URL still contains the placeholder password")
        if _PLACEHOLDER in self.redis_url.get_secret_value():
            problems.append("REDIS_URL still contains the placeholder password")
        if self.embedding_provider == "fake":
            problems.append("EMBEDDING_PROVIDER must not be fake")
        if self.chat_provider == "fake":
            problems.append("CHAT_PROVIDER must not be fake")
        if self._uses_gemini and not self.gemini_allowed_in_production:
            problems.append("Gemini's free plan is not private: see GEMINI_ALLOWED_IN_PRODUCTION")
        if self.total_monthly_budget_usd is None:
            problems.append("TOTAL_MONTHLY_BUDGET_USD must be set")
        if self.fake_tickets_enabled:
            problems.append("FAKE_TICKETS_ENABLED must be off")
        if self.log_level == "DEBUG":
            problems.append("LOG_LEVEL must not be DEBUG")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


class MigrationSettings(_EnvSettings):
    """Owner-role credentials, loaded only by Alembic and never by the API."""

    migration_database_url: SecretStr


@lru_cache
def get_settings() -> Settings:
    return Settings()
