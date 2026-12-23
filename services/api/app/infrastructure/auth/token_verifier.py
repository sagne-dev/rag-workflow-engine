"""Verifies OIDC access tokens against the login provider's published keys."""

import logging
import threading
import time
from http import HTTPStatus
from typing import Protocol

import jwt

from app.core.errors import AppError
from app.modules.identity.schemas import VerifiedIdentity

logger = logging.getLogger(__name__)

# Asymmetric only. Never add HS*: it would let the public key act as a secret.
ALLOWED_ALGORITHMS = ("RS256", "ES256")
CLOCK_SKEW_SECONDS = 30


class AuthenticationError(AppError):
    status_code = HTTPStatus.UNAUTHORIZED
    code = "NOT_AUTHENTICATED"
    headers = {"WWW-Authenticate": "Bearer"}  # noqa: RUF012

    def __init__(self) -> None:
        # One message for every cause, so callers cannot probe the checks.
        super().__init__("A valid access token is required.")


class AuthUnavailableError(AppError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "AUTH_UNAVAILABLE"

    def __init__(self) -> None:
        super().__init__("Sign-in cannot be verified right now. Try again shortly.")


class KeySource(Protocol):
    def get(self, key_id: str) -> jwt.PyJWK | None: ...


class JwksKeySource:
    """Caches signing keys, refreshing on expiry or when an unknown key appears."""

    MAX_AGE_SECONDS = 300
    # Tokens choose their own key ID, so limit how often one can cause a fetch.
    MIN_FETCH_INTERVAL_SECONDS = 10

    def __init__(self, url: str) -> None:
        self._client = jwt.PyJWKClient(url, cache_jwk_set=False, timeout=5)
        self._lock = threading.Lock()
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched_at = float("-inf")
        self._attempted_at = float("-inf")

    def get(self, key_id: str) -> jwt.PyJWK | None:
        with self._lock:
            now = time.monotonic()
            expired = now - self._fetched_at > self.MAX_AGE_SECONDS
            may_fetch = now - self._attempted_at > self.MIN_FETCH_INTERVAL_SECONDS
            if (expired or key_id not in self._keys) and may_fetch:
                self._attempted_at = now
                if self._fetch():
                    self._fetched_at = now
                    expired = False
            if expired:
                raise AuthUnavailableError
            return self._keys.get(key_id)

    def _fetch(self) -> bool:
        try:
            keys = self._client.get_signing_keys()
        except jwt.PyJWTError as exc:
            logger.warning(
                "Signing keys could not be fetched",
                extra={"dependency": "auth", "error_type": type(exc).__name__},
            )
            return False
        self._keys = {key.key_id: key for key in keys if key.key_id}
        return True


class TokenVerifier:
    def __init__(self, *, issuer: str, audience: str, keys: KeySource) -> None:
        self._issuer = issuer
        self._audience = audience
        self._keys = keys

    def verify(self, token: str) -> VerifiedIdentity:
        try:
            header = jwt.get_unverified_header(token)
            key_id = header.get("kid")
            if header.get("alg") not in ALLOWED_ALGORITHMS or not isinstance(key_id, str):
                raise AuthenticationError
            key = self._keys.get(key_id)
            if key is None:
                raise AuthenticationError
            claims = jwt.decode(
                token,
                key,
                algorithms=list(ALLOWED_ALGORITHMS),
                issuer=self._issuer,
                audience=self._audience,
                leeway=CLOCK_SKEW_SECONDS,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            logger.info("Token rejected", extra={"error_type": type(exc).__name__})
            raise AuthenticationError from None

        return VerifiedIdentity(
            issuer=self._issuer,
            subject=claims["sub"],
            email=_text(claims.get("email")),
            # `is True`: a provider sending the string "false" must not pass.
            email_verified=claims.get("email_verified") is True,
            display_name=_text(claims.get("name")),
        )


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
