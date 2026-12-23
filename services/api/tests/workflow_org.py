"""An organization that can request actions, without a running worker."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from httpx2 import Response
from sqlalchemy import func, select, update

from app.core.permissions import Role
from app.infrastructure.database.session import Database, set_tenant_context
from app.modules.integrations.models import Integration, Provider
from app.modules.integrations.tickets import CreatedTicket, Ticket
from app.modules.workflows.models import WorkflowJob, WorkflowRun
from app.modules.workflows.runner import WorkflowRunner
from tests.api_client import ApiUser, add_member

FORM = {"title": "Printer broken", "description": "It prints nothing.", "priority": "high"}


@dataclass
class ScriptedTickets:
    """A ticket system that keeps its tickets, and whose behaviour a test can change."""

    providers: list[Provider] = field(default_factory=lambda: [Provider.FAKE])
    tickets: dict[str, Ticket] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)
    # Called before or after a ticket is stored; may raise.
    before: Callable[[], None] | None = None
    after: Callable[[], None] | None = None
    looking: Callable[[], None] | None = None

    def connect(self, integration: Integration) -> "ScriptedTickets":
        return self

    def check(self) -> None:
        return None

    def create(self, ticket: Ticket, mark: str) -> CreatedTicket:
        self.calls.append("create")
        if self.before:
            self.before()
        self.tickets[f"{len(self.tickets) + 1}:{mark}"] = ticket
        if self.after:
            self.after()
        return self._ticket(mark)

    def find(self, mark: str, since: datetime) -> CreatedTicket | None:
        self.calls.append("find")
        if self.looking:
            self.looking()
        return self._ticket(mark) if any(mark in key for key in self.tickets) else None

    def _ticket(self, mark: str) -> CreatedTicket:
        number = next(key for key in self.tickets if mark in key).partition(":")[0]
        return CreatedTicket(id=number, url=f"https://tickets.test/{number}")


@dataclass
class WorkflowOrg:
    database: Database
    owner: ApiUser
    tenant_id: str
    tickets: ScriptedTickets = field(default_factory=ScriptedTickets)

    def connect(self) -> str:
        """Switch the action on, using the practice connection."""
        made = self.owner.call("POST", self.tenant_id, "/integrations", {"provider": "fake"})
        assert made.status_code == 201, made.text
        integration_id = str(made.json()["id"])
        assert self.configure(integration_id=integration_id).status_code == 200
        return integration_id

    def configure(self, user: ApiUser | None = None, **changes: object) -> Response:
        path = "/workflows/report_problem"
        return (user or self.owner).call("PATCH", self.tenant_id, path, changes)

    def join(self, name: str, role: Role) -> ApiUser:
        user = ApiUser(self.owner.client, name)
        add_member(self.database, self.tenant_id, user, role)
        return user

    def submit(self, user: ApiUser, key: UUID | None = None, **changes: object) -> Response:
        body = {
            "action": "report_problem",
            "input": {**FORM, **changes},
            "idempotency_key": str(key or uuid4()),
        }
        return user.call("POST", self.tenant_id, "/workflow-runs", body)

    def request(self, user: ApiUser) -> str:
        response = self.submit(user)
        assert response.status_code == 202, response.text
        return str(response.json()["id"])

    def step(self, user: ApiUser, run_id: str, step: str) -> Response:
        return user.call("POST", self.tenant_id, f"/workflow-runs/{run_id}/{step}")

    def approved(self, requester: ApiUser) -> str:
        run_id = self.request(requester)
        assert self.step(self.owner, run_id, "approve").status_code == 200
        return run_id

    def get(self, run_id: str, user: ApiUser | None = None) -> dict[str, Any]:
        response = (user or self.owner).call("GET", self.tenant_id, f"/workflow-runs/{run_id}")
        assert response.status_code == 200, response.text
        body: dict[str, Any] = response.json()
        return body

    def state(self, run_id: str) -> tuple[str, str | None]:
        body = self.get(run_id)
        return body["status"], body["error_code"]

    def run(self, run_id: str) -> None:
        """What the worker would do next with this request."""
        runner = WorkflowRunner(self.database, self.tickets, pause=lambda _: None)
        runner.process(UUID(self.tenant_id), UUID(run_id))

    def run_when_due(self, run_id: str) -> None:
        self.make_due(run_id)
        self.run(run_id)

    def make_due(self, run_id: str) -> None:
        with self.database.transaction() as session:
            set_tenant_context(session, UUID(self.tenant_id))
            session.execute(update(WorkflowJob).values(available_at=func.now()))
            session.execute(update(Integration).values(next_send_at=func.now()))

    def job(self) -> tuple[int, timedelta] | None:
        """Attempts and remaining waiting time of the only job."""
        with self.database.transaction() as session:
            set_tenant_context(session, UUID(self.tenant_id))
            row = session.execute(
                select(WorkflowJob.attempts, WorkflowJob.available_at, func.now())
            ).one_or_none()
            return (row[0], row[1] - row[2]) if row else None

    def rows(self) -> list[WorkflowRun]:
        with self.database.transaction() as session:
            set_tenant_context(session, UUID(self.tenant_id))
            return list(session.scalars(select(WorkflowRun)))


def open_workflow_org(database: Database, owner: ApiUser, slug: str = "acme") -> WorkflowOrg:
    return WorkflowOrg(database, owner, owner.create_tenant(slug))
