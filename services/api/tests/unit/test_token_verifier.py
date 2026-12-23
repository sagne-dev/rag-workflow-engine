import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.infrastructure.auth.token_verifier import (
    AuthenticationError,
    AuthUnavailableError,
    JwksKeySource,
)
from tests.tokens import KEY_ID, PRIVATE_KEY, StaticKeys, make_claims, make_token, make_verifier


def test_valid_token() -> None:
    identity = make_verifier().verify(make_token("alice"))
    assert identity.subject == "subject-alice"
    assert identity.email == "alice@example.test"
    assert identity.email_verified is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 120},
        {"iss": "https://evil.test"},
        {"aud": "another-api"},
        {"nbf": int(time.time()) + 600},
        {"exp": None},
        {"iat": None},
        {"sub": None},
        {"aud": None},
        {"iss": None},
    ],
)
def test_bad_claims_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(AuthenticationError):
        make_verifier().verify(make_token(**overrides))


def _signed(key: Any, algorithm: str, key_id: str | None = KEY_ID) -> str:  # noqa: ANN401
    headers = {"kid": key_id} if key_id else None
    return jwt.encode(make_claims(), key, algorithm=algorithm, headers=headers)


def test_other_signers_and_algorithms_are_rejected() -> None:
    stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tokens = {
        "wrong key": _signed(stranger, "RS256"),
        "unknown key id": _signed(PRIVATE_KEY, "RS256", "other"),
        "missing key id": _signed(PRIVATE_KEY, "RS256", None),
        "unsigned": _signed(None, "none"),
        "shared secret": _signed("x" * 32, "HS256"),
        "algorithm not allowed": _signed(PRIVATE_KEY, "RS512"),
        "garbage": "not-a-token",
        "empty": "",
    }
    for reason, token in tokens.items():
        with pytest.raises(AuthenticationError):
            make_verifier().verify(token)
            pytest.fail(f"accepted: {reason}")


@pytest.mark.parametrize("value", ["true", "false", 1, None])
def test_only_boolean_true_verifies_an_email(value: object) -> None:
    assert make_verifier().verify(make_token(email_verified=value)).email_verified is False


class _Provider:
    """Replaces the network call inside JwksKeySource."""

    def __init__(self) -> None:
        self.calls = 0
        self.down = False

    def get_signing_keys(self) -> list[jwt.PyJWK]:
        self.calls += 1
        if self.down:
            raise jwt.PyJWKClientConnectionError("down")
        key = StaticKeys().get(KEY_ID)
        assert key is not None
        return [key]


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [1000.0]
    monkeypatch.setattr("app.infrastructure.auth.token_verifier.time.monotonic", lambda: now[0])
    return now


@pytest.fixture
def provider() -> _Provider:
    return _Provider()


@pytest.fixture
def keys(provider: _Provider, clock: list[float]) -> JwksKeySource:
    source = JwksKeySource("https://login.test/keys")
    source._client = provider  # type: ignore[assignment]
    return source


def test_keys_are_cached_then_refreshed(
    keys: JwksKeySource, provider: _Provider, clock: list[float]
) -> None:
    assert keys.get(KEY_ID) and keys.get(KEY_ID)
    assert provider.calls == 1
    clock[0] += 301
    assert keys.get(KEY_ID)
    assert provider.calls == 2


def test_unknown_key_ids_cannot_flood_the_provider(
    keys: JwksKeySource, provider: _Provider, clock: list[float]
) -> None:
    keys.get(KEY_ID)
    clock[0] += 11
    assert [keys.get(f"random-{i}") for i in range(50)] == [None] * 50
    assert provider.calls == 2


def test_provider_outage(keys: JwksKeySource, provider: _Provider, clock: list[float]) -> None:
    keys.get(KEY_ID)
    provider.down = True
    clock[0] += 100
    assert keys.get(KEY_ID)  # Cached keys still work.
    clock[0] += 300
    with pytest.raises(AuthUnavailableError):
        keys.get(KEY_ID)
