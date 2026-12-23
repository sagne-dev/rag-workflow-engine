"""Making requests and looking at them."""

from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import ColumnElement
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParams
from app.core.permissions import Permission, TenantActor
from app.infrastructure.database.errors import violated_constraint
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.identity.models import User
from app.modules.integrations import repository as integrations
from app.modules.integrations.tickets import Ticket
from app.modules.workflows import jobs, repository
from app.modules.workflows.actions import ACTIONS, ActionKey
from app.modules.workflows.configuration import may_decide, needs_approval
from app.modules.workflows.exceptions import (
    ActionOffError,
    FormInvalidError,
    KeyReusedError,
    RunNotFoundError,
)
from app.modules.workflows.models import WorkflowRun
from app.modules.workflows.schemas import (
    Destination,
    Person,
    RunCreate,
    RunResponse,
    RunStep,
    RunSummary,
    RunView,
)
from app.modules.workflows.status import RunStatus

APPROVAL_PERIOD = timedelta(days=7)


def submit(session: Session, actor: TenantActor, data: RunCreate) -> RunResponse:
    """Save the request. It runs after approval, or at once where none is needed."""
    actor.require(Permission.WORKFLOWS_REQUEST)
    try:
        form, ticket = ACTIONS[data.action].prepare(data.input)
    except ValidationError as exc:
        raise FormInvalidError(exc) from None
    content = form.model_dump(mode="json")

    earlier = _find_earlier(session, actor, data, content)
    if earlier is not None:
        return describe(session, actor, earlier)

    settings = repository.get_settings(session, tenant_id=actor.tenant_id, action=data.action)
    connection = settings.integration_id and integrations.get(
        session, tenant_id=actor.tenant_id, integration_id=settings.integration_id
    )
    if not connection:
        raise ActionOffError
    waits = needs_approval(session, actor, settings)
    run = WorkflowRun(
        id=uuid4(),
        tenant_id=actor.tenant_id,
        action=data.action,
        requested_by=actor.user_id,
        idempotency_key=data.idempotency_key,
        input=content,
        ticket=ticket.model_dump(mode="json"),
        integration_id=connection.id,
        provider=connection.provider,
        destination=connection.target,
        approval_required=waits,
        status=RunStatus.WAITING if waits else RunStatus.QUEUED,
        expires_at=datetime.now(UTC) + APPROVAL_PERIOD,
    )
    try:
        with session.begin_nested():
            session.add(run)
    except IntegrityError as exc:
        if violated_constraint(exc) != "uq_workflow_runs_tenant_id_requested_by_idempotency_key":
            raise
        # The same form arrived twice at the same moment.
        earlier = _find_earlier(session, actor, data, content)
        if earlier is None:
            raise
        return describe(session, actor, earlier)
    jobs.enqueue(session, run, run.expires_at if waits else None)
    audit.record(session, actor, AuditAction.WORKFLOW_REQUESTED, run.id, {"action": run.action})
    return describe(session, actor, run)


def _find_earlier(
    session: Session, actor: TenantActor, data: RunCreate, content: dict[str, object]
) -> WorkflowRun | None:
    run = repository.find_by_key(
        session, tenant_id=actor.tenant_id, user_id=actor.user_id, key=data.idempotency_key
    )
    if run is not None and (run.action, run.input) != (data.action, content):
        raise KeyReusedError
    return run


def list_runs(
    session: Session, actor: TenantActor, view: RunView, page: PageParams
) -> Page[RunSummary]:
    actor.require(Permission.WORKFLOWS_REQUEST)
    conditions: Collection[ColumnElement[bool]] = ()
    if view is RunView.MINE:
        conditions = [repository.requested_by(actor.user_id)]
    elif view is RunView.ALL:
        actor.require(Permission.WORKFLOWS_VIEW_ALL)
    else:
        actor.require(Permission.WORKFLOWS_APPROVE)
        conditions = repository.awaiting_decision(actor.user_id, _decidable(session, actor))
    rows, total = repository.list_page(
        session, tenant_id=actor.tenant_id, conditions=conditions, page=page
    )
    items = [_summary(run, requester) for run, requester in rows]
    return Page(items=items, limit=page.limit, offset=page.offset, total=total)


def _decidable(session: Session, actor: TenantActor) -> list[str]:
    return [
        key
        for key in ACTIONS
        if may_decide(
            actor, repository.get_settings(session, tenant_id=actor.tenant_id, action=key)
        )
    ]


def get_run(session: Session, actor: TenantActor, run_id: UUID) -> RunResponse:
    return describe(session, actor, find(session, actor, run_id))


def find(session: Session, actor: TenantActor, run_id: UUID, *, lock: bool = False) -> WorkflowRun:
    """The request, if the actor may see it. Otherwise it seems not to exist."""
    actor.require(Permission.WORKFLOWS_REQUEST)
    run = repository.get(session, tenant_id=actor.tenant_id, run_id=run_id, lock=lock)
    if run is None or not (
        run.requested_by == actor.user_id or actor.can(Permission.WORKFLOWS_VIEW_ALL)
    ):
        raise RunNotFoundError
    return run


def describe(session: Session, actor: TenantActor, run: WorkflowRun) -> RunResponse:
    session.flush()
    session.refresh(run)  # Times are set by the database.
    people = repository.people(session, run)
    return RunResponse(
        **_summary(run, people.get(run.requested_by)).model_dump(),
        ticket=Ticket.model_validate(run.ticket),
        destination=Destination(provider=run.provider, target=run.destination),
        approval_required=run.approval_required,
        error_code=run.error_code,
        decided_by=_person(run.decided_by, people.get(run.decided_by)) if run.decided_by else None,
        decided_at=run.decided_at,
        finished_at=run.finished_at,
        expires_at=run.expires_at,
        external_id=run.external_id,
        external_url=run.external_url,
        allowed=_allowed_steps(session, actor, run),
    )


def _allowed_steps(session: Session, actor: TenantActor, run: WorkflowRun) -> list[RunStep]:
    if run.status is RunStatus.UNCLEAR:
        return [RunStep.CHECK] if actor.can(Permission.WORKFLOWS_VIEW_ALL) else []
    if run.status is not RunStatus.WAITING:
        return []
    if run.requested_by == actor.user_id:
        return [RunStep.CANCEL]
    settings = repository.get_settings(session, tenant_id=actor.tenant_id, action=run.action)
    return [RunStep.APPROVE, RunStep.REJECT] if may_decide(actor, settings) else []


def _summary(run: WorkflowRun, requester: User | None) -> RunSummary:
    return RunSummary(
        id=run.id,
        action=ActionKey(run.action),
        title=run.ticket["title"],
        status=run.status,
        requested_by=_person(run.requested_by, requester),
        created_at=run.created_at,
    )


def _person(user_id: UUID, user: User | None) -> Person:
    return Person(id=user_id, name=(user.display_name or user.email) if user else None)
