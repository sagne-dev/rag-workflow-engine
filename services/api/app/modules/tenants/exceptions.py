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


class AlreadyMemberError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "ALREADY_MEMBER"

    def __init__(self) -> None:
        super().__init__("This person is already a member of the organization.")


class InvitationExistsError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "INVITATION_EXISTS"

    def __init__(self) -> None:
        super().__init__("This person already has an open invitation.")


class InvitationNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "INVITATION_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("There is no open invitation with this ID.")


class InvalidInvitationError(AppError):
    """One answer for unknown, expired, used and revoked tokens."""

    status_code = HTTPStatus.BAD_REQUEST
    code = "INVALID_INVITATION"

    def __init__(self) -> None:
        super().__init__("This invitation is not valid. Ask for a new one.")


class EmailNotVerifiedError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "EMAIL_NOT_VERIFIED"

    def __init__(self) -> None:
        super().__init__("Verify your email address with your login provider first.")


class InvitationEmailMismatchError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "INVITATION_EMAIL_MISMATCH"

    def __init__(self) -> None:
        super().__init__("This invitation was sent to a different email address.")
