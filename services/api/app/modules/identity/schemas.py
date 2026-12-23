"""Identity data passed between layers and returned by the API."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class VerifiedIdentity:
    """Claims from a token whose signature and validity were checked."""

    issuer: str
    subject: str
    email: str | None
    email_verified: bool
    display_name: str | None


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: UUID
    email: str
    # From this request's token, not stored: verification can be withdrawn.
    email_verified: bool
    display_name: str | None


class UserResponse(BaseModel):
    id: UUID
    email: str
    email_verified: bool
    display_name: str | None
