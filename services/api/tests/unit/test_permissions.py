from uuid import uuid4

import pytest

from app.core.permissions import Permission, PermissionDeniedError, Role, TenantActor


def _actor(role: Role) -> TenantActor:
    return TenantActor(tenant_id=uuid4(), user_id=uuid4(), role=role)


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("permission", list(Permission))
def test_permission_matrix(role: Role, permission: Permission) -> None:
    everyone = {Permission.TENANT_VIEW, Permission.DOCUMENTS_VIEW, Permission.CHAT_USE}
    allowed = (
        role is Role.OWNER
        or (role is Role.ADMIN and permission is not Permission.WORKFLOWS_SET_APPROVERS)
        or permission in everyone
        or (
            role is Role.MEMBER
            and permission in {Permission.DOCUMENTS_UPLOAD, Permission.WORKFLOWS_REQUEST}
        )
    )
    if allowed:
        _actor(role).require(permission)
    else:
        with pytest.raises(PermissionDeniedError):
            _actor(role).require(permission)


@pytest.mark.parametrize("actor", list(Role))
@pytest.mark.parametrize("target", list(Role))
def test_who_can_manage_whom(actor: Role, target: Role) -> None:
    allowed = actor is Role.OWNER or (actor is Role.ADMIN and target in {Role.MEMBER, Role.VIEWER})
    if allowed:
        _actor(actor).require_can_manage(target)
    else:
        with pytest.raises(PermissionDeniedError):
            _actor(actor).require_can_manage(target)


def test_managing_checks_every_role_involved() -> None:
    """An admin may not promote a member to admin."""
    with pytest.raises(PermissionDeniedError):
        _actor(Role.ADMIN).require_can_manage(Role.MEMBER, Role.ADMIN)
