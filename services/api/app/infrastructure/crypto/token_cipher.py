"""Encrypts the access tokens of connections before they are stored."""

import secrets
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import SecretStr

KEY_BYTES = 32
_NONCE_BYTES = 12
# Written first, so that another method can be introduced later.
_VERSION = b"\x01"


class TokenUnreadableError(Exception):
    """The key was changed, or the stored value was altered or belongs elsewhere."""


class TokenCipher:
    """AES-256-GCM. A token only opens for the connection it was encrypted for.

    So a stored value that is copied to another organization's row is useless there.
    """

    def __init__(self, key: bytes) -> None:
        if len(key) != KEY_BYTES:
            raise ValueError("The key must have 32 bytes")
        self._cipher = AESGCM(key)

    def encrypt(self, token: SecretStr, *, tenant_id: UUID, integration_id: UUID) -> bytes:
        nonce = secrets.token_bytes(_NONCE_BYTES)
        text = token.get_secret_value().encode()
        return (
            _VERSION + nonce + self._cipher.encrypt(nonce, text, _owner(tenant_id, integration_id))
        )

    def decrypt(self, sealed: bytes, *, tenant_id: UUID, integration_id: UUID) -> SecretStr:
        if sealed[:1] != _VERSION:
            raise TokenUnreadableError
        nonce, text = sealed[1 : 1 + _NONCE_BYTES], sealed[1 + _NONCE_BYTES :]
        try:
            opened = self._cipher.decrypt(nonce, text, _owner(tenant_id, integration_id))
        except (InvalidTag, ValueError):
            raise TokenUnreadableError from None
        return SecretStr(opened.decode())


def _owner(tenant_id: UUID, integration_id: UUID) -> bytes:
    return _VERSION + tenant_id.bytes + integration_id.bytes
