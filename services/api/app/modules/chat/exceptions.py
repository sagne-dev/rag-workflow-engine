"""Expected failures in conversations."""

from http import HTTPStatus

from app.core.errors import AppError


class ConversationNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "CONVERSATION_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("There is no conversation with this ID.")


class ConversationFullError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "CONVERSATION_FULL"

    def __init__(self) -> None:
        super().__init__("This conversation has reached its length limit. Start a new one.")


class SourceDeletedError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "SOURCE_DELETED"

    def __init__(self) -> None:
        super().__init__("A document used for this answer was just deleted. Ask again.")
