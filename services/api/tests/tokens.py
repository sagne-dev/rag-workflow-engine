"""Signs test tokens with a throwaway key, standing in for the login provider."""

import time
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.infrastructure.auth.token_verifier import TokenVerifier

ISSUER = "https://login.test/realm"
AUDIENCE = "rag-api"
KEY_ID = "test-key"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class StaticKeys:
    def get(self, key_id: str) -> jwt.PyJWK | None:
        if key_id != KEY_ID:
            return None
        public = jwt.algorithms.RSAAlgorithm.to_jwk(PRIVATE_KEY.public_key(), as_dict=True)
        return jwt.PyJWK({**public, "kid": KEY_ID, "alg": "RS256", "use": "sig"})


def make_verifier() -> TokenVerifier:
    return TokenVerifier(issuer=ISSUER, audience=AUDIENCE, keys=StaticKeys())


def make_claims(name: str = "alice", **overrides: Any) -> dict[str, Any]:  # noqa: ANN401
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": f"subject-{name}",
        "iat": now,
        "exp": now + 300,
        "email": f"{name}@example.test",
        "email_verified": True,
        "name": name.title(),
        **overrides,
    }
    return {key: value for key, value in claims.items() if value is not None}


def make_token(name: str = "alice", **overrides: Any) -> str:  # noqa: ANN401
    return jwt.encode(
        make_claims(name, **overrides), PRIVATE_KEY, algorithm="RS256", headers={"kid": KEY_ID}
    )
