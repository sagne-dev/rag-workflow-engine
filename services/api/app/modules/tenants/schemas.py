"""Request and response shapes for organizations and members."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from app.core.permissions import Permission, Role
from app.modules.identity.service import normalize_email
from app.modules.tenants.models import MembershipStatus

TenantName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Slug = Annotated[
    str, StringConstraints(min_length=3, max_length=50, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
]

# Only a sanity check: accepting needs a login whose provider verified the address.
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(normalize_email),
]


class RequestModel(BaseModel):
    # Reject unknown fields, so a caller learns that e.g. `tenant_id` is not accepted.
    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TenantCreate(RequestModel):
    name: TenantName
    slug: Slug


class TenantUpdate(RequestModel):
    name: TenantName


class TenantResponse(ResponseModel):
    id: UUID
    name: str
    slug: str
    role: Role
    # Lets the web app hide what the caller may not do. Every request is still checked.
    permissions: list[Permission]
    manageable_roles: list[Role]
    created_at: datetime


class MemberUpdate(RequestModel):
    role: Role


class MemberResponse(ResponseModel):
    user_id: UUID
    email: str
    display_name: str | None
    role: Role
    status: MembershipStatus
    created_at: datetime


class InvitationCreate(RequestModel):
    email: Email
    role: Role


class InvitationResponse(ResponseModel):
    id: UUID
    email: str
    role: Role
    expires_at: datetime
    created_at: datetime


class InvitationCreated(InvitationResponse):
    """The only response that ever contains the token; it cannot be retrieved again."""

    token: str = Field(repr=False)


class InvitationAccept(RequestModel):
    token: SecretStr = Field(min_length=1, max_length=128)
