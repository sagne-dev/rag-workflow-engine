"""Expected failures when AI use would cost more than allowed."""

from http import HTTPStatus

from app.core.errors import AppError


class BudgetReachedError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "BUDGET_REACHED"

    def __init__(self) -> None:
        super().__init__("Your organization has no AI budget left for this month.")


class ServiceBudgetReachedError(AppError):
    """All organizations together. The caller's own organization did nothing wrong."""

    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "SERVICE_BUDGET_REACHED"

    def __init__(self) -> None:
        super().__init__("AI features are paused for everyone at the moment.")
