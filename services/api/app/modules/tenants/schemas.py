"""Request and response shapes for organizations and members."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.permissions import Role
from app.modules.tenants.models import MembershipStatus

TenantName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Slug = Annotated[
    str, StringConstraints(min_length=3, max_length=50, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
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
