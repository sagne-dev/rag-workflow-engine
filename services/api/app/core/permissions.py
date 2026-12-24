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
    DOCUMENTS_VIEW = "documents:view"
    # Includes deleting documents one uploaded oneself.
    DOCUMENTS_UPLOAD = "documents:upload"
    DOCUMENTS_MANAGE = "documents:manage"
    # Searching passages and asking questions about them.
    CHAT_USE = "chat:use"
    # Includes seeing and cancelling one's own requests.
    WORKFLOWS_REQUEST = "workflows:request"
    WORKFLOWS_VIEW_ALL = "workflows:view_all"
    # Never one's own requests. Admins also need the action's settings to allow it.
    WORKFLOWS_APPROVE = "workflows:approve"
    WORKFLOWS_CONFIGURE = "workflows:configure"
    # Deciding who approves. Otherwise admins could let themselves approve.
    WORKFLOWS_SET_APPROVERS = "workflows:set_approvers"
    # What AI use costs the organization, but not who caused it.
    USAGE_VIEW = "usage:view"


_PERMISSIONS: Mapping[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.ADMIN: frozenset(Permission) - {Permission.WORKFLOWS_SET_APPROVERS},
    Role.MEMBER: frozenset(
        {
            Permission.TENANT_VIEW,
            Permission.DOCUMENTS_VIEW,
            Permission.DOCUMENTS_UPLOAD,
            Permission.CHAT_USE,
            Permission.WORKFLOWS_REQUEST,
        }
    ),
    Role.VIEWER: frozenset(
        {Permission.TENANT_VIEW, Permission.DOCUMENTS_VIEW, Permission.CHAT_USE}
    ),
}

# Whom each role may invite, change or remove. Admins cannot touch other admins,
# so an admin can never create a peer or promote themselves.
_MANAGEABLE_ROLES: Mapping[Role, frozenset[Role]] = {
    Role.OWNER: frozenset(Role),
    Role.ADMIN: frozenset({Role.MEMBER, Role.VIEWER}),
    Role.MEMBER: frozenset(),
    Role.VIEWER: frozenset(),
}


def permissions_of(role: Role) -> list[Permission]:
    return [permission for permission in Permission if permission in _PERMISSIONS[role]]


def manageable_roles(role: Role) -> list[Role]:
    return [other for other in Role if other in _MANAGEABLE_ROLES[role]]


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

    def can(self, permission: Permission) -> bool:
        return permission in _PERMISSIONS[self.role]

    def require(self, permission: Permission) -> None:
        if not self.can(permission):
            raise PermissionDeniedError

    def require_can_manage(self, *roles: Role) -> None:
        self.require(Permission.MEMBERS_MANAGE)
        if not _MANAGEABLE_ROLES[self.role].issuperset(roles):
            raise PermissionDeniedError
