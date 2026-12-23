from collections.abc import Callable

import pytest

from app.core.config import Settings

type SettingsFactory = Callable[..., Settings]


@pytest.fixture
def make_settings(monkeypatch: pytest.MonkeyPatch) -> SettingsFactory:
    """Build settings from explicit values, isolated from the developer's .env."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)

    def build(**overrides: object) -> Settings:
        values: dict[str, object] = {
            "database_url": "postgresql+psycopg://app_user:s3cret@db.invalid:5432/app",
            "redis_url": "redis://redis.invalid:6379/0",
            "auth_issuer_url": "https://login.test/realm",
            "auth_audience": "rag-api",
            "auth_jwks_url": "https://login.test/realm/keys",
            **overrides,
        }
        return Settings(_env_file=None, **values)  # type: ignore[arg-type]

    return build
