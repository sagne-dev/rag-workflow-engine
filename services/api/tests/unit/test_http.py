"""HTTP behaviour that needs no real database or Redis."""

import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints.health import get_probes
from app.core.errors import AppError
from app.main import create_app
from tests.unit.conftest import SettingsFactory


class _TeapotError(AppError):
    status_code = 418
    code = "TEAPOT"


@pytest.fixture
def app(make_settings: SettingsFactory) -> FastAPI:
    app = create_app(make_settings())

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("password=hunter2")

    @app.get("/teapot")
    def teapot() -> None:
        raise _TeapotError("Short and stout.")

    @app.get("/typed")
    def typed(number: int) -> int:
        return number

    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def _ok() -> None: ...


def _fail() -> None:
    raise ConnectionError("could not connect to db.internal as app_user")


def test_live(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_ready_when_all_checks_pass(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_probes] = lambda: {"database": _ok, "redis": _ok}
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "redis": "ok"}}


def test_not_ready_reports_which_check_failed_without_details(
    app: FastAPI, client: TestClient
) -> None:
    app.dependency_overrides[get_probes] = lambda: {"database": _fail, "redis": _ok}
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "unavailable", "redis": "ok"}
    assert "db.internal" not in response.text


def test_unhandled_error_is_generic_and_correlated(client: TestClient) -> None:
    response = client.get("/boom")
    error = response.json()["error"]
    assert response.status_code == 500
    assert error["code"] == "INTERNAL_ERROR"
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert "hunter2" not in response.text


def test_app_error_uses_its_code(client: TestClient) -> None:
    response = client.get("/teapot")
    assert response.status_code == 418
    assert response.json()["error"]["code"] == "TEAPOT"


def test_validation_error_does_not_echo_input(client: TestClient) -> None:
    response = client.get("/typed", params={"number": "secret-value"})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "query.number"
    assert "secret-value" not in response.text


def test_unknown_route_uses_error_format(client: TestClient) -> None:
    response = client.get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_valid_request_id_is_kept(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"X-Request-ID": "client-id-123"})
    assert response.headers["X-Request-ID"] == "client-id-123"


@pytest.mark.parametrize("bad", ["short", "x" * 65, 'evil", "level": "x'])
def test_unsafe_request_id_is_replaced(client: TestClient, bad: str) -> None:
    response = client.get("/api/v1/health/live", headers={"X-Request-ID": bad})
    assert response.headers["X-Request-ID"].startswith("req_")


@pytest.mark.parametrize(
    ("origin", "allowed"), [("http://localhost:3000", True), ("https://evil.example", False)]
)
def test_cors_allows_only_the_web_origin(client: TestClient, origin: str, allowed: bool) -> None:
    response = client.get("/api/v1/health/live", headers={"Origin": origin})
    assert ("access-control-allow-origin" in response.headers) is allowed


def test_api_docs_are_hidden_in_production(make_settings: SettingsFactory) -> None:
    settings = make_settings(
        app_env="production",
        web_origin="https://app.example.com",
        embedding_provider="openai",
        chat_provider="openai",
        openai_api_key="test",
        total_monthly_budget_usd="1",
    )
    app = create_app(settings)
    client = TestClient(app)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_access_log_is_json_without_query_string(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    # pytest swaps stdout per test, so point the live handler at the captured one.
    import sys

    handler = logging.getLogger().handlers[0]
    assert isinstance(handler, logging.StreamHandler)
    handler.setStream(sys.stdout)
    client.get("/api/v1/health/live", params={"token": "hunter2"})
    output = capsys.readouterr().out
    entries = [json.loads(line) for line in output.splitlines()]
    entry = next(item for item in entries if item["message"] == "Request completed")
    assert (entry["path"], entry["status"]) == ("/api/v1/health/live", 200)
    assert entry["request_id"].startswith("req_")
    assert "hunter2" not in output
