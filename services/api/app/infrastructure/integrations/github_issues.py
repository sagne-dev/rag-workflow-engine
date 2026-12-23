"""Creates tickets as issues in one private GitHub repository."""

import time
from collections.abc import Mapping
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import httpx2
from pydantic import SecretStr

from app.modules.integrations.tickets import (
    CreatedTicket,
    Ticket,
    TicketRefusedError,
    TicketSystemBusyError,
    TicketSystemUnreachableError,
)

_API = "https://api.github.com"
_WEBSITE = "https://github.com/"
_PAGE_SIZE = 100
_MAX_PAGES = 10
# GitHub asks for at least a minute when it does not say how long to wait.
_DEFAULT_PAUSE = 60.0
_OFFLINE_PAUSE = 10.0
# The connection never opened, so GitHub cannot have received anything.
_NEVER_SENT = (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout)


def github_client(transport: httpx2.BaseTransport | None = None) -> httpx2.Client:
    """Talks to GitHub only. Following a redirect could hand the token to someone else."""
    return httpx2.Client(
        base_url=_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ticket-connector",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=10,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    )


class GitHubIssues:
    """`repository` must already be checked to have the form `owner/name`."""

    def __init__(self, http: httpx2.Client, repository: str, token: SecretStr) -> None:
        self._http = http
        self._path = f"/repos/{repository}"
        self._repository = repository
        self._token = token

    def check(self) -> str:
        name = self._require_private_repository()
        # Whether the token may also write only shows when the first ticket is sent.
        self._read(f"{self._path}/issues", {"per_page": 1})
        return name

    def create(self, ticket: Ticket, mark: str) -> CreatedTicket:
        # Again each time: the repository may have been made public since.
        self._require_private_repository()
        issue = {
            "title": ticket.title,
            "body": f"{ticket.body}\n\n{_hidden(mark)}",
            "labels": list(ticket.labels),
        }
        try:
            response = self._send("POST", f"{self._path}/issues", json=issue)
        except _NEVER_SENT as exc:
            raise TicketSystemBusyError(_OFFLINE_PAUSE) from exc
        except httpx2.HTTPError as exc:
            raise TicketSystemUnreachableError from exc
        _raise_for_status(response)
        return _to_ticket(_json(response))

    def find(self, mark: str, since: datetime) -> CreatedTicket | None:
        """GitHub's search is delayed by minutes, so this reads the list itself."""
        query: dict[str, str | int] = {
            "state": "all",
            "since": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            # Oldest first: the original comes before any copy someone made of it.
            "sort": "created",
            "direction": "asc",
            "per_page": _PAGE_SIZE,
        }
        for page in range(1, _MAX_PAGES + 1):
            issues = self._read(f"{self._path}/issues", {**query, "page": page})
            if not isinstance(issues, list):
                raise TicketSystemUnreachableError
            for issue in issues:
                # The list also contains pull requests.
                if "pull_request" not in issue and _hidden(mark) in (issue.get("body") or ""):
                    return _to_ticket(issue)
            if len(issues) < _PAGE_SIZE:
                return None
        raise TicketSystemUnreachableError  # Too many to be sure that it is not there.

    def _require_private_repository(self) -> str:
        """Nothing has been sent yet, so every passing failure here is safe to repeat."""
        try:
            repository = self._read(self._path)
        except TicketSystemUnreachableError as exc:
            raise TicketSystemBusyError(_OFFLINE_PAUSE) from exc
        if not isinstance(repository, dict):
            raise TicketSystemBusyError(_OFFLINE_PAUSE)
        name = str(repository.get("full_name"))
        if name.lower() != self._repository.lower():
            raise TicketRefusedError("REPOSITORY_MOVED")
        if repository.get("private") is not True:
            raise TicketRefusedError("REPOSITORY_PUBLIC")
        if repository.get("archived"):
            raise TicketRefusedError("REPOSITORY_ARCHIVED")
        if not repository.get("has_issues"):
            raise TicketRefusedError("ISSUES_OFF")
        return name

    def _read(self, path: str, query: Mapping[str, str | int] | None = None) -> Any:  # noqa: ANN401
        try:
            response = self._send("GET", path, params=query)
        except httpx2.HTTPError as exc:
            raise TicketSystemUnreachableError from exc
        _raise_for_status(response)
        return _json(response)

    def _send(self, method: str, path: str, **options: Any) -> httpx2.Response:  # noqa: ANN401
        headers = {"Authorization": f"Bearer {self._token.get_secret_value()}"}
        return self._http.request(method, path, headers=headers, **options)


def _hidden(mark: str) -> str:
    """A comment that GitHub does not show. Forms cannot contain one."""
    return f"<!-- request:{mark} -->"


_REFUSALS: Mapping[int, str] = {
    HTTPStatus.UNAUTHORIZED: "TOKEN_REFUSED",
    HTTPStatus.FORBIDDEN: "TOKEN_NOT_ALLOWED",
    HTTPStatus.NOT_FOUND: "REPOSITORY_NOT_FOUND",
    HTTPStatus.GONE: "ISSUES_OFF",
}


def _raise_for_status(response: httpx2.Response) -> None:
    if response.is_success:
        return
    if response.is_redirect:
        raise TicketRefusedError("REPOSITORY_MOVED")
    if _is_rate_limited(response):
        raise TicketSystemBusyError(_pause(response.headers))
    if response.is_client_error:
        raise TicketRefusedError(_REFUSALS.get(response.status_code, "TICKET_REFUSED"))
    raise TicketSystemUnreachableError


def _is_rate_limited(response: httpx2.Response) -> bool:
    if response.status_code == HTTPStatus.TOO_MANY_REQUESTS:
        return True
    return response.status_code == HTTPStatus.FORBIDDEN and (
        "retry-after" in response.headers
        or response.headers.get("x-ratelimit-remaining") == "0"
        or "rate limit" in response.text.lower()
    )


def _pause(headers: Mapping[str, str]) -> float:
    asked = headers.get("retry-after", "")
    if asked.isdecimal():
        return max(float(asked), 1)
    reset = headers.get("x-ratelimit-reset", "")
    if headers.get("x-ratelimit-remaining") == "0" and reset.isdecimal():
        return max(float(reset) - time.time(), 1)
    return _DEFAULT_PAUSE


def _json(response: httpx2.Response) -> Any:  # noqa: ANN401
    try:
        return response.json()
    except ValueError as exc:
        raise TicketSystemUnreachableError from exc


def _to_ticket(issue: Any) -> CreatedTicket:  # noqa: ANN401
    number = issue.get("number") if isinstance(issue, dict) else None
    if not isinstance(number, int):
        raise TicketSystemUnreachableError
    url = issue.get("html_url")
    # People will click on it, so it must lead to GitHub.
    is_github = isinstance(url, str) and url.startswith(_WEBSITE)
    return CreatedTicket(id=f"#{number}", url=url if is_github else None)
