"""Expected failures in workflows."""

from http import HTTPStatus

from pydantic import ValidationError

from app.core.errors import AppError, validation_details


class ActionNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "ACTION_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("There is no action with this name.")


class ActionOffError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "ACTION_OFF"

    def __init__(self) -> None:
        super().__init__("This action is not set up in your organization.")


class FormInvalidError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "VALIDATION_ERROR"

    def __init__(self, error: ValidationError) -> None:
        super().__init__("The request is invalid.")
        self.details = validation_details(error.errors(), prefix=("body", "input"))


class KeyReusedError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "IDEMPOTENCY_KEY_REUSED"

    def __init__(self) -> None:
        super().__init__("This key was already used for a different request.")


class RunNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "RUN_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("There is no request with this ID.")


class RunStatusError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "RUN_STATUS_CHANGED"

    def __init__(self) -> None:
        super().__init__("This is no longer possible: the request has moved on.")


class SelfDecisionError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "OWN_REQUEST"

    def __init__(self) -> None:
        super().__init__("Someone else has to decide about your request.")


class DestinationChangedError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "DESTINATION_CHANGED"

    def __init__(self) -> None:
        super().__init__("The action now leads somewhere else. A new request is needed.")


class DraftNotPossibleError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "DRAFT_NOT_POSSIBLE"

    def __init__(self) -> None:
        super().__init__("The AI could not fill in the form from this text.")


class ApprovalNeededError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "APPROVAL_NEEDED"

    def __init__(self) -> None:
        super().__init__("Only an organization with a single member can do without approval.")


class ClaimLostError(Exception):
    """Another worker run has taken over this job."""


class RunFailedError(Exception):
    """The request must not or cannot be carried out, now or later."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
