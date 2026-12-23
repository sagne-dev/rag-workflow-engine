"""Roles and what each one may do. This is the only place the matrix is defined."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from uuid import UUID

from app.core.errors import AppError


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class Permission(StrEnum):
    TENANT_VIEW = "tenant:view"
    TENANT_UPDATE = "tenant:update"
    MEMBERS_VIEW = "members:view"
    MEMBERS_MANAGE = "members:manage"


_PERMISSIONS: Mapping[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.ADMIN: frozenset(Permission),
    Role.MEMBER: frozenset({Permission.TENANT_VIEW}),
    Role.VIEWER: frozenset({Permission.TENANT_VIEW}),
}

# Whom each role may invite, change or remove. Admins cannot touch other admins,
# so an admin can never create a peer or promote themselves.
_MANAGEABLE_ROLES: Mapping[Role, frozenset[Role]] = {
    Role.OWNER: frozenset(Role),
    Role.ADMIN: frozenset({Role.MEMBER, Role.VIEWER}),
    Role.MEMBER: frozenset(),
    Role.VIEWER: frozenset(),
}


class PermissionDeniedError(AppError):
    status_code = HTTPStatus.FORBIDDEN
    code = "PERMISSION_DENIED"

    def __init__(self) -> None:
        super().__init__("Your role does not allow this action.")


@dataclass(frozen=True, slots=True)
class TenantActor:
    """A user whose active membership in a tenant has been verified."""

    tenant_id: UUID
    user_id: UUID
    role: Role

    def require(self, permission: Permission) -> None:
        if permission not in _PERMISSIONS[self.role]:
            raise PermissionDeniedError

    def require_can_manage(self, *roles: Role) -> None:
        self.require(Permission.MEMBERS_MANAGE)
        if not _MANAGEABLE_ROLES[self.role].issuperset(roles):
            raise PermissionDeniedError
