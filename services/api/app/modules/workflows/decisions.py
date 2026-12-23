"""Approving, rejecting and cancelling requests, and checking unclear ones."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.permissions import Permission, PermissionDeniedError, TenantActor
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.tenants.service import lock_and_refresh
from app.modules.workflows import jobs, repository
from app.modules.workflows.configuration import may_decide
from app.modules.workflows.exceptions import (
    DestinationChangedError,
    RunStatusError,
    SelfDecisionError,
)
from app.modules.workflows.models import WorkflowRun, WorkflowSettings
from app.modules.workflows.requests import describe, find
from app.modules.workflows.schemas import RunResponse
from app.modules.workflows.status import RunStatus


def approve(session: Session, actor: TenantActor, run_id: UUID) -> RunResponse:
    actor, run, settings = _open_for_decision(session, actor, run_id)
    if run.integration_id is None or run.integration_id != settings.integration_id:
        raise DestinationChangedError
    return _decide(session, actor, run, RunStatus.QUEUED, AuditAction.WORKFLOW_APPROVED)


def reject(session: Session, actor: TenantActor, run_id: UUID) -> RunResponse:
    actor, run, _ = _open_for_decision(session, actor, run_id)
    return _decide(session, actor, run, RunStatus.REJECTED, AuditAction.WORKFLOW_REJECTED)


def cancel(session: Session, actor: TenantActor, run_id: UUID) -> RunResponse:
    """Withdraw one's own request while nobody has decided about it."""
    run = find(session, actor, run_id, lock=True)
    if run.requested_by != actor.user_id:
        raise PermissionDeniedError
    _require_waiting(run)
    run.become(RunStatus.CANCELLED)
    jobs.remove(session, run)
    audit.record(session, actor, AuditAction.WORKFLOW_CANCELLED, run.id)
    return describe(session, actor, run)


def check_again(session: Session, actor: TenantActor, run_id: UUID) -> RunResponse:
    """Look once more for a ticket that may have been created, and create it if not."""
    run = find(session, actor, run_id, lock=True)
    actor.require(Permission.WORKFLOWS_VIEW_ALL)
    if run.status is not RunStatus.UNCLEAR:
        raise RunStatusError
    run.become(RunStatus.QUEUED)
    jobs.enqueue(session, run)
    audit.record(session, actor, AuditAction.WORKFLOW_CHECK_REQUESTED, run.id)
    return describe(session, actor, run)


def _open_for_decision(
    session: Session, actor: TenantActor, run_id: UUID
) -> tuple[TenantActor, WorkflowRun, WorkflowSettings]:
    actor = lock_and_refresh(session, actor)
    run = find(session, actor, run_id, lock=True)
    if run.requested_by == actor.user_id:
        raise SelfDecisionError
    settings = repository.get_settings(session, tenant_id=actor.tenant_id, action=run.action)
    if not may_decide(actor, settings):
        raise PermissionDeniedError
    _require_waiting(run)
    return actor, run, settings


def _require_waiting(run: WorkflowRun) -> None:
    if run.status is not RunStatus.WAITING or run.expires_at <= datetime.now(UTC):
        raise RunStatusError


def _decide(
    session: Session, actor: TenantActor, run: WorkflowRun, status: RunStatus, event: AuditAction
) -> RunResponse:
    run.become(status)
    run.decided_by = actor.user_id
    run.decided_at = datetime.now(UTC)
    if status is RunStatus.QUEUED:
        jobs.enqueue(session, run)
    else:
        jobs.remove(session, run)
    audit.record(session, actor, event, run.id)
    return describe(session, actor, run)
