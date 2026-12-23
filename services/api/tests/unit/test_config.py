import pytest
from pydantic import ValidationError

from app.core.config import Environment
from app.infrastructure.providers.factory import build_embeddings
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


@pytest.mark.parametrize(
    ("override", "problem"),
    [
        ({"web_origin": "http://app.example.com"}, "WEB_ORIGIN"),
        ({"database_url": "postgresql+psycopg://u:change_me@h/db"}, "DATABASE_URL"),
        ({"redis_url": "redis://:change_me@h:6379/0"}, "REDIS_URL"),
        ({"log_level": "DEBUG"}, "LOG_LEVEL"),
        ({"embedding_provider": "fake"}, "EMBEDDING_PROVIDER"),
        ({"auth_issuer_url": "http://login.test"}, "AUTH_ISSUER_URL"),
        ({"auth_jwks_url": "http://login.test/keys"}, "AUTH_JWKS_URL"),
    ],
)
def test_unsafe_production_is_rejected(
    make_settings: SettingsFactory, override: dict[str, str], problem: str
) -> None:
    safe = {
        "app_env": "production",
        "web_origin": "https://app.example.com",
        "embedding_provider": "openai",
        "openai_api_key": "s3cret",
    }
    make_settings(**safe)
    with pytest.raises(ValidationError, match=problem):
        make_settings(**{**safe, **override})
