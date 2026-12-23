from concurrent.futures import ThreadPoolExecutor

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.core.config import Settings
from app.main import create_app
from tests.tokens import make_token

pytestmark = pytest.mark.integration
ME = "/api/v1/auth/me"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_first_login_creates_one_user(client: TestClient) -> None:
    first = client.get(ME, headers=_auth(make_token("alice")))
    second = client.get(ME, headers=_auth(make_token("alice")))
    assert first.status_code == 200
    assert first.json()["email"] == "alice@example.test"
    assert first.json() == second.json()


def test_simultaneous_first_logins_get_the_same_user(client: TestClient) -> None:
    headers = _auth(make_token("alice"))
    with ThreadPoolExecutor(5) as pool:
        responses = list(pool.map(lambda _: client.get(ME, headers=headers), range(5)))
    assert {response.status_code for response in responses} == {200}
    assert len({response.json()["id"] for response in responses}) == 1


def test_email_change_keeps_the_account(client: TestClient) -> None:
    before = client.get(ME, headers=_auth(make_token("alice"))).json()
    after = client.get(ME, headers=_auth(make_token("alice", email="New@Example.test"))).json()
    assert after["id"] == before["id"]
    assert after["email"] == "new@example.test"


def test_same_email_on_another_login_is_a_different_user(client: TestClient) -> None:
    alice = client.get(ME, headers=_auth(make_token("alice"))).json()
    other = client.get(ME, headers=_auth(make_token("mallory", email="alice@example.test"))).json()
    assert other["id"] != alice["id"]


@pytest.mark.parametrize("headers", [{}, _auth("bad"), {"Authorization": "Basic YTpi"}])
def test_missing_or_bad_token(client: TestClient, headers: dict[str, str]) -> None:
    response = client.get(ME, headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_token_without_email_is_refused(client: TestClient) -> None:
    response = client.get(ME, headers=_auth(make_token(email=None)))
    assert (response.status_code, response.json()["error"]["code"]) == (403, "EMAIL_REQUIRED")


def test_real_keycloak_token(test_settings: Settings, engine: Engine) -> None:
    """The one test that uses the real login server and its published keys."""
    response = httpx2.post(
        f"{test_settings.auth_issuer_url}/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "rag-dev-cli",
            "username": "carol",
            "password": "local-dev-only",
            "scope": "openid email profile",
        },
    )
    response.raise_for_status()
    tokens = response.json()
    with TestClient(create_app(test_settings)) as client:
        me = client.get(ME, headers=_auth(tokens["access_token"]))
        assert me.status_code == 200, me.text
        assert me.json()["email"] == "carol@example.test"
        assert me.json()["email_verified"] is False
        # An ID token proves login to a client; it is not meant for this API.
        assert client.get(ME, headers=_auth(tokens["id_token"])).status_code == 401
