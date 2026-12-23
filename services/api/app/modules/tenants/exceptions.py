"""Expected failures in tenant management."""

from http import HTTPStatus

from app.core.errors import AppError


class TenantAccessDeniedError(AppError):
    """Used for both missing and forbidden tenants, so neither can be discovered."""

    status_code = HTTPStatus.FORBIDDEN
    code = "TENANT_ACCESS_DENIED"

    def __init__(self) -> None:
        super().__init__("You do not have access to this resource.")


class SlugTakenError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "SLUG_TAKEN"

    def __init__(self) -> None:
        super().__init__("This organization address is already in use.")


class MemberNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "MEMBER_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("This person is not a member of the organization.")


class LastOwnerError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "LAST_OWNER"

    def __init__(self) -> None:
        super().__init__("An organization must keep at least one owner.")
