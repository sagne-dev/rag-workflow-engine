"""Expected failures of AI providers, as shown to clients."""

from http import HTTPStatus

from app.core.errors import AppError


class AIUnavailableError(AppError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "AI_UNAVAILABLE"

    def __init__(self, *, limit_reached: bool = False) -> None:
        super().__init__(
            "The AI service has reached its usage limit. Try again later."
            if limit_reached
            else "The AI service did not respond properly. Try again shortly."
        )


class AssistantBusyError(AppError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "ASSISTANT_BUSY"
    headers = {"Retry-After": "10"}  # noqa: RUF012  # never changed

    def __init__(self) -> None:
        super().__init__("The AI service is busy with other requests. Try again shortly.")
