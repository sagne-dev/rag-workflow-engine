from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.core.permissions import Role
from app.infrastructure.database.session import Database
from tests.api_client import ApiUser, add_member, audit_events, error_of

pytestmark = pytest.mark.integration
DENIED = (403, "PERMISSION_DENIED")


@pytest.fixture
def owner(client: TestClient) -> ApiUser:
    return ApiUser(client, "owner")


@pytest.fixture
def tenant_id(owner: ApiUser) -> str:
    return owner.create_tenant("acme")


@pytest.fixture
def team(client: TestClient, database: Database, tenant_id: str) -> dict[Role, ApiUser]:
    team = {role: ApiUser(client, role.value) for role in Role}
    for role, user in team.items():
        if role is not Role.OWNER:
            add_member(database, tenant_id, user, role)
    return team


def test_creator_becomes_owner(owner: ApiUser, tenant_id: str, database: Database) -> None:
    listed = owner.get("/tenants").json()
    assert listed["total"] == 1
    assert (listed["items"][0]["id"], listed["items"][0]["role"]) == (tenant_id, "owner")
    [event] = audit_events(database, tenant_id)
    assert event.action == "tenant.created"
    assert str(event.actor_user_id) == owner.id
    assert event.request_id is not None


def test_members_learn_what_they_may_do(team: dict[Role, ApiUser]) -> None:
    [seen] = team[Role.VIEWER].get("/tenants").json()["items"]
    assert seen["permissions"] == ["tenant:view", "documents:view", "chat:use"]
    assert seen["manageable_roles"] == []
    [seen] = team[Role.ADMIN].get("/tenants").json()["items"]
    assert "members:manage" in seen["permissions"]
    assert seen["manageable_roles"] == ["member", "viewer"]


def test_slug_is_unique_and_failure_leaves_nothing(
    client: TestClient, owner: ApiUser, tenant_id: str
) -> None:
    other = ApiUser(client, "other")
    assert error_of(other.post("/tenants", {"name": "X", "slug": "acme"})) == (409, "SLUG_TAKEN")
    assert other.get("/tenants").json()["total"] == 0


@pytest.mark.parametrize(
    "body",
    [
        {"name": " ", "slug": "acme"},
        {"name": "Acme", "slug": "No Spaces"},
        {"name": "Acme", "slug": "-acme"},
        {"name": "Acme", "slug": "acme", "role": "owner"},
    ],
)
def test_invalid_tenant_is_rejected(owner: ApiUser, body: dict[str, str]) -> None:
    assert error_of(owner.post("/tenants", body)) == (422, "VALIDATION_ERROR")


@pytest.mark.parametrize("role", list(Role))
def test_role_matrix(team: dict[Role, ApiUser], tenant_id: str, role: Role) -> None:
    user = team[role]
    manager = role in {Role.OWNER, Role.ADMIN}
    assert user.get(f"/tenants/{tenant_id}").json()["role"] == role.value
    assert user.get(f"/tenants/{tenant_id}/members").status_code == (200 if manager else 403)
    renamed = user.patch(f"/tenants/{tenant_id}", {"name": "New"})
    assert renamed.status_code == (200 if manager else 403)


def test_members_are_paged(owner: ApiUser, team: dict[Role, ApiUser], tenant_id: str) -> None:
    page = owner.get(f"/tenants/{tenant_id}/members?limit=3&offset=2").json()
    assert (len(page["items"]), page["total"]) == (2, 4)
    assert owner.get(f"/tenants/{tenant_id}/members?limit=101").status_code == 422


def test_admin_cannot_reach_owner_or_admin_roles(team: dict[Role, ApiUser], tenant_id: str) -> None:
    admin, members = team[Role.ADMIN], f"/tenants/{tenant_id}/members"
    owner_id, member_id = team[Role.OWNER].id, team[Role.MEMBER].id
    assert error_of(admin.patch(f"{members}/{admin.id}", {"role": "owner"})) == DENIED
    assert error_of(admin.patch(f"{members}/{owner_id}", {"role": "viewer"})) == DENIED
    assert error_of(admin.delete(f"{members}/{owner_id}")) == DENIED
    assert error_of(admin.patch(f"{members}/{member_id}", {"role": "admin"})) == DENIED
    assert admin.patch(f"{members}/{member_id}", {"role": "viewer"}).status_code == 200


@pytest.mark.parametrize("role", [Role.MEMBER, Role.VIEWER])
def test_ordinary_members_cannot_manage_but_can_leave(
    team: dict[Role, ApiUser], tenant_id: str, role: Role
) -> None:
    user, members = team[role], f"/tenants/{tenant_id}/members"
    assert error_of(user.patch(f"{members}/{user.id}", {"role": "owner"})) == DENIED
    assert error_of(user.delete(f"{members}/{team[Role.ADMIN].id}")) == DENIED
    assert user.delete(f"{members}/{user.id}").status_code == 204
    assert error_of(user.get(f"/tenants/{tenant_id}")) == (403, "TENANT_ACCESS_DENIED")


def test_last_owner_is_protected(owner: ApiUser, team: dict[Role, ApiUser], tenant_id: str) -> None:
    own = f"/tenants/{tenant_id}/members/{owner.id}"
    assert error_of(owner.delete(own)) == (409, "LAST_OWNER")
    assert error_of(owner.patch(own, {"role": "member"})) == (409, "LAST_OWNER")
    promoted = f"/tenants/{tenant_id}/members/{team[Role.ADMIN].id}"
    assert owner.patch(promoted, {"role": "owner"}).status_code == 200
    assert owner.delete(own).status_code == 204


def test_changes_are_audited_and_refusals_are_not(
    owner: ApiUser, team: dict[Role, ApiUser], tenant_id: str, database: Database
) -> None:
    members, viewer_id = f"/tenants/{tenant_id}/members", team[Role.VIEWER].id
    owner.patch(f"{members}/{viewer_id}", {"role": "member"})
    owner.patch(f"{members}/{viewer_id}", {"role": "member"})  # No change, no event.
    team[Role.MEMBER].delete(f"{members}/{viewer_id}")
    owner.delete(f"{members}/{viewer_id}")
    events = [(event.action, event.details) for event in audit_events(database, tenant_id)]
    assert events == [
        ("tenant.created", {}),
        ("member.role_changed", {"from": "viewer", "to": "member"}),
        ("member.removed", {"role": "member"}),
    ]


def test_two_owners_leaving_at_once_keeps_one(client: TestClient, database: Database) -> None:
    first, second = ApiUser(client, "first"), ApiUser(client, "second")
    ids = {first.name: first.id, second.name: second.id}
    for attempt in range(8):
        tenant_id = first.create_tenant(f"race-{attempt}")
        add_member(database, tenant_id, second, Role.OWNER)

        def leave(user: ApiUser, tenant_id: str = tenant_id) -> int:
            return user.delete(f"/tenants/{tenant_id}/members/{ids[user.name]}").status_code

        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(leave, [first, second])) == [204, 409]


def test_owners_demoting_each_other_at_once(client: TestClient, database: Database) -> None:
    """The slower request must notice that its sender is no longer an owner."""
    first, second = ApiUser(client, "first"), ApiUser(client, "second")
    ids = {first.name: first.id, second.name: second.id}
    for attempt in range(8):
        tenant_id = first.create_tenant(f"duel-{attempt}")
        add_member(database, tenant_id, second, Role.OWNER)

        def demote(pair: tuple[ApiUser, ApiUser], tenant_id: str = tenant_id) -> int:
            actor, target = pair
            path = f"/tenants/{tenant_id}/members/{ids[target.name]}"
            return actor.patch(path, {"role": "member"}).status_code

        with ThreadPoolExecutor(2) as pool:
            results = sorted(pool.map(demote, [(first, second), (second, first)]))
        assert results == [200, 403]
