"""Expected failures in handling connections."""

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


class ProviderUnavailableError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "PROVIDER_NOT_AVAILABLE"

    def __init__(self) -> None:
        super().__init__("This kind of connection is not available here.")
