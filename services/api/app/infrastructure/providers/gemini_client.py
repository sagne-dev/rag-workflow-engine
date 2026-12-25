"""Sends requests to Google's Gemini API and waits when its limits ask for that.

Meant for the free plan, which allows few requests per minute and day. Google may use what
is sent there to improve its products, and people may read it.
"""

import re
import time
from collections.abc import Callable, Mapping
from http import HTTPStatus
from typing import Any

import httpx2
from pydantic import SecretStr

_API = "https://generativelanguage.googleapis.com/v1beta/models"
_FIRST_PAUSE = 2.0


class GeminiUnavailableError(Exception):
    """Timeout, outage, or a wrong key or model."""


class GeminiLimitError(GeminiUnavailableError):
    """The limit is reached, and waiting for it would take too long."""


class GeminiRejectedError(Exception):
    """The content was refused; repeating it unchanged cannot help."""


class GeminiClient:
    """`max_pause` is the longest single wait in seconds before trying again."""

    def __init__(
        self,
        api_key: SecretStr,
        *,
        timeout: float,
        max_retries: int,
        max_pause: float,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = httpx2.Client(
            base_url=_API,
            headers={"x-goog-api-key": api_key.get_secret_value()},
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )
        self._max_retries = max_retries
        self._max_pause = max_pause
        self._sleep = sleep

    def call(self, model: str, method: str, body: Mapping[str, Any]) -> dict[str, Any]:
        retries = 0
        while True:
            try:
                return self._send(f"/{model}:{method}", body)
            except _TryAgainError as exc:
                pause = exc.pause or _FIRST_PAUSE * 2**retries
                if retries >= self._max_retries or pause > self._max_pause:
                    error = GeminiLimitError if exc.is_limit else GeminiUnavailableError
                    raise error from exc.__cause__
            self._sleep(pause)
            retries += 1

    def _send(self, path: str, body: Mapping[str, Any]) -> dict[str, Any]:
        try:
            response = self._http.post(path, json=body)
        except httpx2.TransportError as exc:
            raise _TryAgainError from exc
        reply = _json(response)
        if response.is_success:
            return reply
        if response.status_code == HTTPStatus.TOO_MANY_REQUESTS:
            raise _TryAgainError(is_limit=True, pause=_requested_pause(reply))
        if response.is_server_error:
            raise _TryAgainError
        if _is_about_the_content(reply):
            raise GeminiRejectedError
        raise GeminiUnavailableError


class _TryAgainError(Exception):
    def __init__(self, *, is_limit: bool = False, pause: float | None = None) -> None:
        super().__init__()
        self.is_limit = is_limit
        self.pause = pause


def _json(response: httpx2.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        return body
    if response.is_success:
        raise GeminiUnavailableError
    return {}


def _details(reply: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    error = reply.get("error")
    details = error.get("details") if isinstance(error, dict) else None
    return [item for item in details if isinstance(item, dict)] if details else []


def _is_about_the_content(reply: Mapping[str, Any]) -> bool:
    """Google also calls a wrong key an "invalid argument"."""
    error = reply.get("error")
    return (
        isinstance(error, dict)
        and error.get("status") == "INVALID_ARGUMENT"
        and not any(str(item.get("reason")).startswith("API_KEY") for item in _details(reply))
    )


def _requested_pause(reply: Mapping[str, Any]) -> float | None:
    """Google writes it as "37s" or "37.5s"."""
    for item in _details(reply):
        if match := re.fullmatch(r"(\d+(?:\.\d+)?)s", str(item.get("retryDelay"))):
            # A little more, so that the next try is not just too early.
            return float(match[1]) + 1
    return None
