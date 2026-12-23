"""How workers learn about waiting jobs."""

import logging
import time
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.infrastructure.database.session import Database
from app.infrastructure.queue.celery_factory import create_celery
from app.infrastructure.queue.publisher import CeleryJobPublisher
from tests.api_client import ApiUser

pytestmark = pytest.mark.integration


def test_requests_announce_their_job(client: TestClient) -> None:
    owner = ApiUser(client, "owner")
    tenant_id = owner.create_tenant("acme")
    document_id = owner.upload(tenant_id).json()["id"]
    assert owner.upload(tenant_id).status_code == 409  # A refused upload announces nothing.
    owner.documents("DELETE", tenant_id, f"/{document_id}")
    published = client.app.state.job_publisher.published  # type: ignore[attr-defined]
    assert published == [(UUID(tenant_id), UUID(document_id))] * 2


def test_publishing_survives_a_missing_broker(
    test_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    broken = Settings(**{**test_settings.model_dump(), "redis_url": "redis://127.0.0.1:1/0"})
    started = time.monotonic()
    CeleryJobPublisher(create_celery(broken)).publish(uuid4(), uuid4())
    assert time.monotonic() - started < 10
    assert "Could not notify workers" in caplog.text


def test_dispatcher_sends_waiting_jobs(
    client: TestClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.workers import tasks  # Reads settings on import.

    owner = ApiUser(client, "owner")
    tenant_id = owner.create_tenant("acme")
    document_id = owner.upload(tenant_id).json()["id"]
    sent: list[tuple[UUID, UUID]] = []
    monkeypatch.setattr(tasks, "_database", lambda: database)
    monkeypatch.setattr(CeleryJobPublisher, "publish", lambda _, *ids: sent.append(ids))
    tasks.dispatch_jobs()
    assert sent == [(UUID(tenant_id), UUID(document_id))]


def test_unexpected_errors_are_logged_without_their_message(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.workers import tasks  # Reads settings on import.

    def broken() -> None:
        raise ValueError("private text")

    monkeypatch.setattr(tasks, "_dispatch", broken)
    caplog.set_level(logging.DEBUG)
    tasks.dispatch_jobs()
    assert "Task failed" in caplog.text
    assert "private text" not in str([record.__dict__ for record in caplog.records])
