"""Expected failures in handling connections."""

from collections.abc import Mapping
from http import HTTPStatus

from app.core.errors import AppError


class IntegrationNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "INTEGRATION_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("There is no connection with this ID.")


class IntegrationExistsError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "INTEGRATION_EXISTS"

    def __init__(self) -> None:
        super().__init__("Your organization already has this connection.")


class IntegrationLimitError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "INTEGRATION_LIMIT_REACHED"

    def __init__(self) -> None:
        super().__init__("Your organization has reached its limit of connections.")


_REFUSALS: Mapping[str, str] = {
    "TOKEN_REFUSED": "GitHub does not accept this token. It may be mistyped or expired.",
    "TOKEN_NOT_ALLOWED": "This token may not read the repository's issues.",
    "REPOSITORY_NOT_FOUND": "There is no such repository, or this token may not see it.",
    "REPOSITORY_PUBLIC": "This repository is public, so everyone could read the tickets.",
    "REPOSITORY_MOVED": "This repository has a new name or owner. Use the current one.",
    "REPOSITORY_ARCHIVED": "This repository is archived and accepts no new issues.",
    "ISSUES_OFF": "Issues are switched off in this repository.",
}


class ConnectionRefusedByProviderError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY

    def __init__(self, code: str) -> None:
        super().__init__(_REFUSALS.get(code, "GitHub refused this connection."))
        self.code = code


class ProviderNoAnswerError(AppError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "PROVIDER_NO_ANSWER"

    def __init__(self) -> None:
        super().__init__("GitHub gave no usable answer. Try again in a few minutes.")


class ProviderUnavailableError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "PROVIDER_NOT_AVAILABLE"

    def __init__(self) -> None:
        super().__init__("This kind of connection is not available here.")
