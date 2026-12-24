"""Costs, budgets and the storage limit through the API."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.commands.budgets import main as budgets
from app.core.config import Settings
from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.modules.usage import prices
from app.modules.usage.budget import month_start
from app.modules.usage.models import UsageRecord
from app.modules.usage.prices import Price
from tests.api_client import ApiUser, add_member, error_of
from tests.library import Library, open_library
from tests.scripted_chat import ScriptedChat, answer
from tests.workflow_org import open_workflow_org

pytestmark = pytest.mark.integration
DOLLAR = 1_000_000_000
REACHED = (409, "BUDGET_REACHED")


@pytest.fixture
def library(client: TestClient, database: Database, test_settings: Settings) -> Library:
    return open_library(database, test_settings, ApiUser(client, "owner"))


def _app(user: ApiUser) -> FastAPI:
    assert isinstance(user.client.app, FastAPI)
    return user.client.app


def _spend(library: Library, dollars: float, when: datetime | None = None) -> None:
    tenant_id = UUID(library.tenant_id)
    with library.database.transaction() as session:
        set_tenant_context(session, tenant_id)
        session.add(
            UsageRecord(
                tenant_id=tenant_id,
                user_id=UUID(library.owner.id),
                operation="answer",
                provider="openai",
                model="gpt-6.1-terra",
                input_tokens=100,
                output_tokens=10,
                latency_ms=5,
                cost_nano_usd=round(dollars * DOLLAR),
                created_at=when or datetime.now(UTC),
            )
        )


def _summary(library: Library, query: str = "") -> dict[str, object]:
    response = library.owner.call("GET", library.tenant_id, f"/usage/summary{query}")
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def test_summary_adds_up_one_month(library: Library) -> None:
    library.add("a.txt", "hello world")
    this_month = month_start(datetime.now(UTC))
    _spend(library, 1.25, this_month)
    _spend(library, 0.5, this_month)
    _spend(library, 3, this_month - timedelta(seconds=1))
    summary = _summary(library)
    assert (summary["budget_usd"], summary["spent_usd"]) == (5, 1.75)
    assert summary["unpriced_calls"] == 0
    models = summary["models"]
    assert isinstance(models, list)
    assert [(row["operation"], row["calls"], row["cost_usd"]) for row in models] == [
        ("answer", 2, 1.75),
        ("embedding", 1, 0),
    ]
    assert summary["storage"] == {
        "used_bytes": 11,
        "limit_bytes": 1000 * 1024 * 1024,
        "documents": 1,
        "document_limit": 1000,
    }
    earlier = _summary(library, f"?month={(this_month - timedelta(days=1)):%Y-%m}")
    assert earlier["spent_usd"] == 3


def test_nobody_learns_who_caused_it(library: Library) -> None:
    library.add("a.txt", "hello")
    response = library.owner.call("GET", library.tenant_id, "/usage/events")
    [event] = response.json()["items"]
    assert set(event) == {
        "created_at",
        "operation",
        "provider",
        "model",
        "input_tokens",
        "output_tokens",
        "latency_ms",
        "cost_usd",
    }
    for path in ("/usage/events", "/usage/summary"):
        assert library.owner.id not in library.owner.call("GET", library.tenant_id, path).text


@pytest.mark.parametrize(
    "month", ["2026-13", "december", "2026-12-01", "0000-01", "9999-12", "2026-12\n"]
)
def test_odd_months_are_refused(library: Library, month: str) -> None:
    for path in ("summary", "events"):
        query = urlencode({"month": month})
        response = library.owner.call("GET", library.tenant_id, f"/usage/{path}?{query}")
        assert error_of(response) == (422, "VALIDATION_ERROR")


def test_only_owners_and_admins_see_costs(library: Library) -> None:
    for role, allowed in [(Role.ADMIN, True), (Role.MEMBER, False), (Role.VIEWER, False)]:
        user = ApiUser(library.owner.client, f"a-{role}")
        add_member(library.database, library.tenant_id, user, role)
        for path in ("/usage/summary", "/usage/events"):
            response = user.call("GET", library.tenant_id, path)
            if allowed:
                assert response.status_code == 200
            else:
                assert error_of(response) == (403, "PERMISSION_DENIED")


def test_spent_budget_stops_ai_and_nothing_else(library: Library) -> None:
    document_id = library.add("a.txt", "Refunds take 14 days.")
    asked = library.owner.call(
        "POST", library.tenant_id, "/chat/query", {"question": "When are refunds paid?"}
    )
    conversation = f"/conversations/{asked.json()['conversation_id']}"
    waiting = library.owner.upload(library.tenant_id, b"later", "b.txt").json()["id"]
    _spend(library, 5)

    call, tenant_id = library.owner.call, library.tenant_id
    before = len(library.usage())
    for path, body in [
        ("/chat/query", {"question": "When?"}),
        ("/search", {"query": "refunds"}),
        (f"/documents/{document_id}/reprocess", None),
    ]:
        assert error_of(call("POST", tenant_id, path, body)) == REACHED, path
    assert error_of(library.owner.upload(tenant_id, b"new", "c.txt")) == REACHED
    library.process(waiting)
    state = call("GET", tenant_id, f"/documents/{waiting}").json()
    assert (state["status"], state["error_code"]) == ("failed", "BUDGET_REACHED")
    assert len(library.usage()) == before, "No provider may have been asked."

    for path in ("/documents", f"/documents/{document_id}", "/conversations", conversation):
        assert call("GET", tenant_id, path).status_code == 200, path
    assert call("DELETE", tenant_id, conversation).status_code == 204

    # More money makes everything work again.
    assert budgets(["set", "acme", "6"]) == 0
    assert _summary(library)["budget_usd"] == 6
    assert call("POST", tenant_id, "/search", {"query": "refunds"}).status_code == 200
    assert call("POST", tenant_id, f"/documents/{waiting}/reprocess").status_code == 202
    library.process(waiting)
    assert call("GET", tenant_id, f"/documents/{waiting}").json()["status"] == "indexed"


def test_spent_budget_stops_form_filling_but_not_requests(
    client: TestClient, database: Database
) -> None:
    org = open_workflow_org(database, ApiUser(client, "owner"), "acme")
    org.connect()
    assert budgets(["set", "acme", "0"]) == 0
    owner = ApiUser(client, "owner")
    draft = owner.call(
        "POST", org.tenant_id, "/workflows/report_problem/draft", {"text": "It broke."}
    )
    assert error_of(draft) == REACHED
    assert org.request(owner)


def test_last_months_spending_does_not_count(library: Library) -> None:
    _spend(library, 100, month_start(datetime.now(UTC)) - timedelta(seconds=1))
    response = library.owner.call("POST", library.tenant_id, "/search", {"query": "x"})
    assert response.status_code == 200


def test_one_organization_cannot_use_up_anothers_budget(
    library: Library, client: TestClient, database: Database, test_settings: Settings
) -> None:
    other = open_library(database, test_settings, ApiUser(client, "other"), "other")
    _spend(library, 5)
    assert other.owner.call("POST", other.tenant_id, "/search", {"query": "x"}).status_code == 200
    assert _summary(other)["spent_usd"] == 0


def test_the_total_stops_everyone_without_naming_amounts(
    library: Library, client: TestClient, database: Database, test_settings: Settings
) -> None:
    other = open_library(database, test_settings, ApiUser(client, "other"), "other")
    app = _app(library.owner)
    app.state.budget = replace(app.state.budget, total_nano_usd=3 * DOLLAR)
    _spend(library, 2)
    assert other.owner.call("POST", other.tenant_id, "/search", {"query": "x"}).status_code == 200
    _spend(library, 1)
    response = other.owner.call("POST", other.tenant_id, "/search", {"query": "x"})
    assert error_of(response) == (503, "SERVICE_BUDGET_REACHED")
    assert not any(character.isdigit() for character in response.json()["error"]["message"])


@pytest.fixture
def paid_chat(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each scripted reply costs one dollar."""
    known = {**prices._PRICES, ("scripted", "scripted-v1"): Price(DOLLAR // 10, 0)}
    monkeypatch.setattr(prices, "_PRICES", known)
    yield


def test_simultaneous_questions_exceed_the_budget_only_by_those_under_way(
    library: Library, paid_chat: None
) -> None:
    library.add("a.txt", "Refunds take 14 days.")
    app = _app(library.owner)
    chat = ScriptedChat([answer()] * 40)
    app.state.assistant = replace(app.state.assistant, chat=chat)
    app.state.chat_limits = app.state.assistant.limits
    assert budgets(["set", "acme", "2"]) == 0

    def ask(_: int) -> int:
        body = {"question": "When are refunds paid?"}
        return library.owner.call("POST", library.tenant_id, "/chat/query", body).status_code

    with ThreadPoolExecutor(6) as pool:
        first = list(pool.map(ask, range(6)))
    assert set(first) <= {200, 409, 429, 503}
    spent = _summary(library)["spent_usd"]
    assert isinstance(spent, float | int)
    assert spent == len(chat.prompts) <= 6, "Every reply is paid for exactly once."
    while spent < 2:  # The machine may have been slow enough to refuse some.
        assert ask(0) == 200
        spent += 1
    asked = len(chat.prompts)
    assert ask(0) == 409
    assert len(chat.prompts) == asked


def test_unknown_prices_are_shown_as_unknown(library: Library) -> None:
    library.add("a.txt", "Refunds take 14 days.")
    app = _app(library.owner)
    app.state.assistant = replace(app.state.assistant, chat=ScriptedChat([answer()]))
    library.owner.call("POST", library.tenant_id, "/chat/query", {"question": "Refunds?"})
    assert _summary(library)["unpriced_calls"] == 1
    items = library.owner.call("GET", library.tenant_id, "/usage/events").json()["items"]
    assert [item["cost_usd"] for item in items if item["provider"] == "scripted"] == [None]


def test_storage_limit(library: Library) -> None:
    uploader = _app(library.owner).state.document_uploader
    limits = replace(uploader.limits, bytes_per_tenant=10)
    _app(library.owner).state.document_uploader = replace(uploader, limits=limits)
    first = library.owner.upload(library.tenant_id, b"123456", "a.txt")
    assert first.status_code == 202
    too_much = library.owner.upload(library.tenant_id, b"12345", "b.txt")
    assert error_of(too_much) == (409, "STORAGE_LIMIT_REACHED")
    assert library.owner.upload(library.tenant_id, b"1234", "c.txt").status_code == 202


def test_operator_command(library: Library, capsys: pytest.CaptureFixture[str]) -> None:
    _spend(library, 1.5)
    assert budgets(["set", "acme", "20"]) == 0
    assert budgets(["set", "acme", "12.50"]) == 0
    assert budgets(["set", "nobody", "20"]) == 1
    capsys.readouterr()
    assert budgets(["list"]) == 0
    assert capsys.readouterr().out.splitlines()[1].split() == ["acme", "$12.50", "$1.50"]
    assert budgets(["reset", "acme"]) == 0
    assert _summary(library)["budget_usd"] == 5


def test_costs_are_recorded_when_they_happen(library: Library, paid_chat: None) -> None:
    library.add("a.txt", "Refunds take 14 days.")
    app = _app(library.owner)
    app.state.assistant = replace(app.state.assistant, chat=ScriptedChat([answer()]))
    library.owner.call("POST", library.tenant_id, "/chat/query", {"question": "Refunds?"})
    with library.database.transaction() as session:
        set_tenant_context(session, UUID(library.tenant_id))
        costs = session.scalars(
            select(UsageRecord.cost_nano_usd).where(UsageRecord.operation == "answer")
        ).all()
    assert costs == [DOLLAR]
