"""Answers like GitHub's API. Tests never contact the real one."""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx2

TOKEN = "github_pat_" + "t0ken" * 6
REPOSITORY = "Acme/tickets"


@dataclass
class FakeGitHub:
    repository: dict[str, Any] = field(
        default_factory=lambda: {
            "full_name": REPOSITORY,
            "private": True,
            "archived": False,
            "has_issues": True,
        }
    )
    issues: list[dict[str, Any]] = field(default_factory=list)
    requests: list[httpx2.Request] = field(default_factory=list)
    # Answers instead of the normal ones, by "METHOD last-part-of-path".
    instead: dict[str, Callable[[httpx2.Request], httpx2.Response]] = field(default_factory=dict)

    @property
    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._answer)

    def reply(
        self,
        route: str,
        status: int,
        body: object = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.instead[route] = lambda _: httpx2.Response(status, json=body, headers=headers)

    def fail(self, route: str, error: type[httpx2.TransportError]) -> None:
        def answer(request: httpx2.Request) -> httpx2.Response:
            raise error("no answer")

        self.instead[route] = answer

    @property
    def calls(self) -> list[str]:
        return [_route(request) for request in self.requests]

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        assert request.url.host == "api.github.com"
        assert request.url.scheme == "https"
        if instead := self.instead.get(_route(request)):
            return instead(request)
        if request.headers["authorization"] != f"Bearer {TOKEN}":
            return httpx2.Response(401, json={"message": "Bad credentials"})
        if request.url.path.lower() == f"/repos/{REPOSITORY}".lower():
            return httpx2.Response(200, json=self.repository)
        if request.method == "POST":
            number = len(self.issues) + 1
            url = f"https://github.com/{REPOSITORY}/issues/{number}"
            self.issues.append({**json.loads(request.content), "number": number, "html_url": url})
            return httpx2.Response(201, json=self.issues[-1])
        size, page = (int(request.url.params.get(name, 1)) for name in ("per_page", "page"))
        return httpx2.Response(200, json=self.issues[(page - 1) * size : page * size])


def _route(request: httpx2.Request) -> str:
    return f"{request.method} {request.url.path.rpartition('/')[2]}"
