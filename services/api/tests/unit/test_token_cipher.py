from uuid import uuid4

import pytest
from pydantic import SecretStr

from app.infrastructure.crypto.token_cipher import TokenCipher, TokenUnreadableError

TENANT, INTEGRATION = uuid4(), uuid4()
TOKEN = SecretStr("github_pat_example")
KEY = bytes(range(32))


def _sealed() -> bytes:
    return TokenCipher(KEY).encrypt(TOKEN, tenant_id=TENANT, integration_id=INTEGRATION)


def test_a_token_can_be_read_back() -> None:
    sealed = _sealed()
    assert b"github_pat" not in sealed
    assert sealed != _sealed()  # Equal tokens do not look equal.
    opened = TokenCipher(KEY).decrypt(sealed, tenant_id=TENANT, integration_id=INTEGRATION)
    assert opened == TOKEN


def test_a_token_only_opens_for_its_own_connection() -> None:
    cipher = TokenCipher(KEY)
    for tenant_id, integration_id in [(uuid4(), INTEGRATION), (TENANT, uuid4())]:
        with pytest.raises(TokenUnreadableError):
            cipher.decrypt(_sealed(), tenant_id=tenant_id, integration_id=integration_id)


def test_another_key_or_a_changed_value_is_refused() -> None:
    sealed = _sealed()
    flipped = sealed[:-1] + bytes([sealed[-1] ^ 1])
    for key, value in [
        (bytes(32), sealed),
        (KEY, flipped),
        (KEY, b"\x02" + sealed[1:]),
        (KEY, sealed[:10]),
        (KEY, b""),
    ]:
        with pytest.raises(TokenUnreadableError):
            TokenCipher(key).decrypt(value, tenant_id=TENANT, integration_id=INTEGRATION)


def test_a_short_key_is_refused() -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        TokenCipher(bytes(16))
