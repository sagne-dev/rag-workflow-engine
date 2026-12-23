"""Maps a verified login to an internal user."""

from http import HTTPStatus

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.infrastructure.database.session import set_identity_context, set_user_context
from app.modules.identity import repository
from app.modules.identity.schemas import CurrentUser, VerifiedIdentity


class EmailRequiredError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "EMAIL_REQUIRED"

    def __init__(self) -> None:
        super().__init__("Your login account must provide an email address.")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def resolve_user(session: Session, identity: VerifiedIdentity) -> CurrentUser:
    """Find the user for this login, creating or refreshing the record as needed."""
    if not identity.email:
        raise EmailRequiredError
    email = normalize_email(identity.email)
    login = {"issuer": identity.issuer, "subject": identity.subject}

    set_identity_context(session, **login)
    user = repository.find_by_login(session, **login)
    if user is None:
        repository.insert_if_absent(
            session, **login, email=email, display_name=identity.display_name
        )
        user = repository.find_by_login(session, **login)
        if user is None:
            raise RuntimeError("User is missing directly after insert")
    if user.email != email or user.display_name != identity.display_name:
        user.email = email
        user.display_name = identity.display_name
        session.flush()

    set_user_context(session, user.id)
    return CurrentUser(
        id=user.id,
        email=user.email,
        email_verified=identity.email_verified,
        display_name=user.display_name,
    )
