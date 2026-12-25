import base64

import pytest
from pydantic import ValidationError

from app.core.config import Environment
from app.infrastructure.integrations.factory import build_connector
from app.infrastructure.providers.factory import build_chat, build_embeddings
from tests.unit.conftest import SettingsFactory


def test_development_defaults(make_settings: SettingsFactory) -> None:
    assert make_settings().app_env is Environment.DEVELOPMENT


def test_secrets_are_not_in_repr(make_settings: SettingsFactory) -> None:
    assert "s3cret" not in repr(make_settings())


def test_invalid_url_is_rejected_without_echoing_it(make_settings: SettingsFactory) -> None:
    with pytest.raises(ValidationError) as error:
        make_settings(database_url="mysql://user:hunter2@host/db")
    assert "hunter2" not in str(error.value)


def test_wildcard_origin_is_rejected(make_settings: SettingsFactory) -> None:
    with pytest.raises(ValidationError):
        make_settings(web_origin="*")


def test_openai_needs_a_key(make_settings: SettingsFactory) -> None:
    assert make_settings(openai_api_key="").openai_api_key is None
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        make_settings(embedding_provider="openai", openai_api_key="")
    settings = make_settings(embedding_provider="openai", openai_api_key="s3cret")
    assert "s3cret" not in repr(settings)
    assert build_embeddings(settings).name == "openai"
    assert build_embeddings(make_settings()).name == "fake"


def test_chat_provider_and_model(make_settings: SettingsFactory) -> None:
    assert build_chat(make_settings()).name == "fake"
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        make_settings(chat_provider="openai")
    openai = make_settings(chat_provider="openai", openai_api_key="s3cret", chat_model="")
    assert (build_chat(openai).name, build_chat(openai).model) == ("openai", "gpt-6.1-terra")
    for incomplete in ({"anthropic_api_key": "s3cret"}, {"chat_model": "some-model"}):
        with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY and CHAT_MODEL"):
            make_settings(chat_provider="anthropic", **incomplete)
    anthropic = make_settings(
        chat_provider="anthropic", anthropic_api_key="s3cret", chat_model="some-model"
    )
    assert "s3cret" not in repr(anthropic)
    assert (build_chat(anthropic).name, build_chat(anthropic).model) == ("anthropic", "some-model")


def test_gemini_does_both_jobs_with_one_key(make_settings: SettingsFactory) -> None:
    for job in ("chat_provider", "embedding_provider"):
        with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
            make_settings(**{job: "gemini"}, gemini_api_key="")
    settings = make_settings(
        chat_provider="gemini", embedding_provider="gemini", gemini_api_key="s3cret"
    )
    assert "s3cret" not in repr(settings)
    chat = build_chat(settings)
    assert (chat.name, chat.model) == ("gemini", "gemini-3.1-flash-lite")
    assert build_embeddings(settings).name == "gemini"


def test_gemini_in_production_needs_consent(make_settings: SettingsFactory) -> None:
    values = {
        "app_env": "production",
        "web_origin": "https://app.example.com",
        "embedding_provider": "gemini",
        "chat_provider": "gemini",
        "gemini_api_key": "s3cret",
        "total_monthly_budget_usd": "0",
    }
    with pytest.raises(ValidationError, match="GEMINI_ALLOWED_IN_PRODUCTION"):
        make_settings(**values)
    settings = make_settings(**values, gemini_allowed_in_production="true")
    assert build_chat(settings).name == "gemini"


@pytest.mark.parametrize(
    ("override", "problem"),
    [
        ({"web_origin": "http://app.example.com"}, "WEB_ORIGIN"),
        ({"database_url": "postgresql+psycopg://u:change_me@h/db"}, "DATABASE_URL"),
        ({"redis_url": "redis://:change_me@h:6379/0"}, "REDIS_URL"),
        ({"log_level": "DEBUG"}, "LOG_LEVEL"),
        ({"fake_tickets_enabled": True}, "FAKE_TICKETS_ENABLED"),
        ({"total_monthly_budget_usd": ""}, "TOTAL_MONTHLY_BUDGET_USD"),
        ({"embedding_provider": "fake"}, "EMBEDDING_PROVIDER"),
        ({"chat_provider": "fake"}, "CHAT_PROVIDER"),
        ({"auth_issuer_url": "http://login.test"}, "AUTH_ISSUER_URL"),
        ({"auth_jwks_url": "http://login.test/keys"}, "AUTH_JWKS_URL"),
        ({"otel_exporter_otlp_endpoint": "http://m.test"}, "OTEL_EXPORTER_OTLP_ENDPOINT"),
    ],
)
def test_unsafe_production_is_rejected(
    make_settings: SettingsFactory, override: dict[str, str], problem: str
) -> None:
    safe = {
        "app_env": "production",
        "web_origin": "https://app.example.com",
        "embedding_provider": "openai",
        "chat_provider": "openai",
        "openai_api_key": "s3cret",
        "total_monthly_budget_usd": "50",
    }
    make_settings(**safe)
    with pytest.raises(ValidationError, match=problem):
        make_settings(**{**safe, **override})


def test_connections_need_a_valid_key(make_settings: SettingsFactory) -> None:
    assert build_connector(make_settings(integration_encryption_key="")).providers == []
    key = base64.b64encode(bytes(32)).decode()
    settings = make_settings(integration_encryption_key=key, fake_tickets_enabled=True)
    assert build_connector(settings).providers == ["github", "fake"]
    assert key not in repr(settings)
    for wrong in ("s3cret!", base64.b64encode(bytes(16)).decode(), "ü"):
        with pytest.raises(ValidationError) as caught:
            make_settings(integration_encryption_key=wrong)
        assert wrong not in str(caught.value)
