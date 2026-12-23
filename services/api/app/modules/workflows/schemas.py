"""Request and response shapes for actions and requests."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.modules.integrations.models import Provider
from app.modules.integrations.tickets import Ticket
from app.modules.workflows.actions import ActionKey
from app.modules.workflows.status import RunStatus


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Destination(BaseModel):
    provider: Provider
    target: str


class ActionResponse(BaseModel):
    key: ActionKey
    name: str
    description: str
    # Null while the action is switched off.
    destination: Destination | None
    integration_id: UUID | None
    approval_required: bool
    admins_can_approve: bool


class ActionUpdate(RequestModel):
    """Only the fields that are present are changed. A null connection switches it off."""

    integration_id: UUID | None = None
    approval_required: bool | None = None
    admins_can_approve: bool | None = None


class RunCreate(RequestModel):
    action: ActionKey
    # Checked against the form of the action.
    input: dict[str, Any]
    # Made once per form by the client, so that sending it twice has no effect.
    idempotency_key: UUID


class DraftRequest(RequestModel):
    # The installation sets the exact limit.
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]


class DraftResponse(BaseModel):
    """A filled-in form for `RunCreate.input`. Nothing has been requested yet."""

    input: dict[str, Any]


class RunView(StrEnum):
    MINE = "mine"
    ALL = "all"
    TO_DECIDE = "to_decide"


class RunStep(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    CANCEL = "cancel"
    CHECK = "check"


class Person(BaseModel):
    id: UUID
    # Null for someone who has left the organization.
    name: str | None


class RunSummary(BaseModel):
    id: UUID
    action: ActionKey
    title: str
    status: RunStatus
    requested_by: Person
    created_at: datetime


class RunResponse(RunSummary):
    # Exactly what is sent, and where.
    ticket: Ticket
    destination: Destination
    approval_required: bool
    error_code: str | None
    decided_by: Person | None
    decided_at: datetime | None
    finished_at: datetime | None
    expires_at: datetime
    external_id: str | None
    external_url: str | None
    # What the caller may do with it now. Every request is still checked.
    allowed: list[RunStep]
