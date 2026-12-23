"""Expected failures of AI providers, as shown to clients."""

from http import HTTPStatus

from app.core.errors import AppError


class AIUnavailableError(AppError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "AI_UNAVAILABLE"

    def __init__(self) -> None:
        super().__init__("The AI service did not respond properly. Try again shortly.")
