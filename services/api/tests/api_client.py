"""Small helpers that keep the API tests readable."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from httpx2 import Response

from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.modules.audit.models import AuditEvent
from app.modules.tenants.models import Membership
from tests.tokens import make_token


@dataclass
class ApiUser:
    client: TestClient
    name: str

    def request(self, method: str, path: str, json: Any = None) -> Response:  # noqa: ANN401
        headers = {"Authorization": f"Bearer {make_token(self.name)}"}
        response: Response = self.client.request(
            method, f"/api/v1{path}", json=json, headers=headers
        )
        return response

    def upload(self, tenant_id: str, content: bytes = b"hello", name: str = "note.txt") -> Response:
        response: Response = self.client.post(
            "/api/v1/documents", files={"file": (name, content)}, headers=self.headers(tenant_id)
        )
        return response

    def headers(self, tenant_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_token(self.name)}", "X-Tenant-ID": tenant_id}

    def documents(self, method: str, tenant_id: str, path: str = "") -> Response:
        response: Response = self.client.request(
            method, f"/api/v1/documents{path}", headers=self.headers(tenant_id)
        )
        return response

    def call(self, method: str, tenant_id: str, path: str, json: Any = None) -> Response:  # noqa: ANN401
        """A request that names the organization in the header."""
        response: Response = self.client.request(
            method, f"/api/v1{path}", json=json, headers=self.headers(tenant_id)
        )
        return response

    def get(self, path: str) -> Response:
        return self.request("GET", path)

    def post(self, path: str, json: Any) -> Response:  # noqa: ANN401
        return self.request("POST", path, json)

    def patch(self, path: str, json: Any) -> Response:  # noqa: ANN401
        return self.request("PATCH", path, json)

    def delete(self, path: str) -> Response:
        return self.request("DELETE", path)

    @property
    def id(self) -> str:
        return str(self.get("/auth/me").json()["id"])

    def create_tenant(self, slug: str) -> str:
        response = self.post("/tenants", {"name": slug.title(), "slug": slug})
        assert response.status_code == 201, response.text
        return str(response.json()["id"])


def error_of(response: Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def add_member(database: Database, tenant_id: str, user: ApiUser, role: Role) -> None:
    """Insert a membership directly, so member tests do not depend on invitations."""
    user_id = UUID(user.id)
    with database.transaction() as session:
        set_tenant_context(session, UUID(tenant_id))
        session.add(Membership(tenant_id=UUID(tenant_id), user_id=user_id, role=role))


def audit_events(database: Database, tenant_id: str) -> list[AuditEvent]:
    with database.transaction() as session:
        set_tenant_context(session, UUID(tenant_id))
        return list(session.query(AuditEvent).order_by(AuditEvent.created_at))
