import json
import time
from datetime import UTC, datetime

import httpx2
import pytest
from pydantic import SecretStr

from app.infrastructure.integrations.github_issues import GitHubIssues, github_client
from app.modules.integrations.tickets import (
    Ticket,
    TicketRefusedError,
    TicketSystemBusyError,
    TicketSystemUnreachableError,
)
from tests.fake_github import REPOSITORY, TOKEN, FakeGitHub

TICKET = Ticket(title="Printer broken", body="It prints nothing.", labels=("priority: high",))
SINCE = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def tickets(github: FakeGitHub) -> GitHubIssues:
    return GitHubIssues(github_client(github.transport), REPOSITORY, SecretStr(TOKEN))


def test_a_ticket_becomes_an_issue(github: FakeGitHub, tickets: GitHubIssues) -> None:
    created = tickets.create(TICKET, "abc")
    assert (created.id, created.url) == ("#1", f"https://github.com/{REPOSITORY}/issues/1")
    # The repository is checked each time before anything is sent.
    assert github.calls == ["GET tickets", "POST issues"]
    assert json.loads(github.requests[1].content) == {
        "title": "Printer broken",
        "body": "It prints nothing.\n\n<!-- request:abc -->",
        "labels": ["priority: high"],
    }


def test_checking_returns_the_official_name(github: FakeGitHub) -> None:
    http = github_client(github.transport)
    assert GitHubIssues(http, REPOSITORY.lower(), SecretStr(TOKEN)).check() == REPOSITORY
    assert github.calls == ["GET tickets", "GET issues"]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"private": False}, "REPOSITORY_PUBLIC"),
        ({"private": None}, "REPOSITORY_PUBLIC"),
        ({"archived": True}, "REPOSITORY_ARCHIVED"),
        ({"has_issues": False}, "ISSUES_OFF"),
        ({"full_name": "someone/else"}, "REPOSITORY_MOVED"),
    ],
)
def test_nothing_is_sent_to_an_unsuitable_repository(
    github: FakeGitHub, tickets: GitHubIssues, change: dict[str, object], code: str
) -> None:
    github.repository |= change
    for act in (tickets.check, lambda: tickets.create(TICKET, "abc")):
        with pytest.raises(TicketRefusedError) as refused:
            act()
        assert refused.value.code == code
    assert github.issues == []


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "TICKET_REFUSED"),
        (401, "TOKEN_REFUSED"),
        (403, "TOKEN_NOT_ALLOWED"),
        (404, "REPOSITORY_NOT_FOUND"),
        (410, "ISSUES_OFF"),
        (422, "TICKET_REFUSED"),
    ],
)
@pytest.mark.parametrize("route", ["GET tickets", "POST issues"])
def test_refusals(
    github: FakeGitHub, tickets: GitHubIssues, route: str, status: int, code: str
) -> None:
    github.reply(route, status, {"message": "No"})
    with pytest.raises(TicketRefusedError) as refused:
        tickets.create(TICKET, "abc")
    assert refused.value.code == code


@pytest.mark.parametrize("route", ["GET tickets", "POST issues"])
def test_redirects_are_not_followed(github: FakeGitHub, tickets: GitHubIssues, route: str) -> None:
    github.reply(route, 307, headers={"location": "https://elsewhere.test/"})
    with pytest.raises(TicketRefusedError, match="REPOSITORY_MOVED"):
        tickets.create(TICKET, "abc")
    assert github.calls[-1] == route


@pytest.mark.parametrize(
    ("status", "headers", "message", "low", "high"),
    [
        (429, {}, "", 60, 60),
        (429, {"retry-after": "90"}, "", 90, 90),
        (429, {"retry-after": "nonsense"}, "", 60, 60),
        (403, {"retry-after": "0"}, "", 1, 1),
        (403, {}, "You have exceeded a secondary rate limit", 60, 60),
        (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "{soon}"}, "", 110, 121),
        (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1"}, "", 1, 1),
    ],
)
def test_requests_to_slow_down(
    github: FakeGitHub,
    tickets: GitHubIssues,
    status: int,
    headers: dict[str, str],
    message: str,
    low: float,
    high: float,
) -> None:
    soon = str(int(time.time()) + 120)
    headers = {name: value.replace("{soon}", soon) for name, value in headers.items()}
    github.reply("POST issues", status, {"message": message}, headers)
    with pytest.raises(TicketSystemBusyError) as busy:
        tickets.create(TICKET, "abc")
    assert low <= busy.value.retry_after <= high


@pytest.mark.parametrize("error", [httpx2.ReadTimeout, httpx2.ConnectError, httpx2.ReadError])
def test_no_answer_before_sending_means_nothing_was_created(
    github: FakeGitHub, tickets: GitHubIssues, error: type[httpx2.TransportError]
) -> None:
    github.fail("GET tickets", error)
    with pytest.raises(TicketSystemBusyError):
        tickets.create(TICKET, "abc")
    github.reply("GET tickets", 502)
    with pytest.raises(TicketSystemBusyError):
        tickets.create(TICKET, "abc")
    assert "POST issues" not in github.calls


def test_no_answer_after_sending_means_unknown(github: FakeGitHub, tickets: GitHubIssues) -> None:
    for error in (httpx2.ReadTimeout, httpx2.WriteError, httpx2.RemoteProtocolError):
        github.fail("POST issues", error)
        with pytest.raises(TicketSystemUnreachableError):
            tickets.create(TICKET, "abc")
    for status, body in [(500, None), (503, None), (201, None), (201, {"number": "x"})]:
        github.reply("POST issues", status, body)
        with pytest.raises(TicketSystemUnreachableError):
            tickets.create(TICKET, "abc")
    # Only if the connection never opened is it certain that nothing arrived.
    github.fail("POST issues", httpx2.ConnectError)
    with pytest.raises(TicketSystemBusyError):
        tickets.create(TICKET, "abc")


def test_a_link_must_lead_to_github(github: FakeGitHub, tickets: GitHubIssues) -> None:
    for url in ("javascript:alert(1)", "https://github.com.evil.test/", None):
        github.reply("POST issues", 201, {"number": 7, "html_url": url})
        created = tickets.create(TICKET, "abc")
        assert (created.id, created.url) == ("#7", None)


def test_a_ticket_is_found_by_its_mark(github: FakeGitHub, tickets: GitHubIssues) -> None:
    others = [{"number": n, "body": None, "html_url": ""} for n in range(1, 151)]
    github.issues = [
        *others,
        {"number": 151, "body": "<!-- request:abc -->", "pull_request": {}},
        {"number": 152, "body": "Edited <!-- request:abc --> later", "html_url": "x"},
        {"number": 153, "body": "A copy <!-- request:abc -->", "html_url": "x"},
    ]
    found = tickets.find("abc", SINCE)
    assert found is not None
    assert found.id == "#152"
    query = github.requests[0].url.params
    assert (query["state"], query["since"]) == ("all", "2026-12-01T09:30:00Z")
    assert tickets.find("ab", SINCE) is None


def test_a_list_too_long_to_read_is_no_answer(github: FakeGitHub, tickets: GitHubIssues) -> None:
    github.issues = [{"number": n, "body": ""} for n in range(1001)]
    with pytest.raises(TicketSystemUnreachableError):
        tickets.find("abc", SINCE)
    assert len(github.requests) == 10
