"""Requests to run an action, in the organization named in the X-Tenant-ID header."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request

from app.api.dependencies import PublisherDep, SelectedTenantActorDep, SessionDep
from app.core.pagination import Page, PageDep
from app.modules.workflows import decisions, requests
from app.modules.workflows.limits import WorkflowLimits
from app.modules.workflows.schemas import RunCreate, RunResponse, RunSummary, RunView

router = APIRouter(prefix="/workflow-runs", tags=["workflows"])


def get_limits(request: Request) -> WorkflowLimits:
    limits: WorkflowLimits = request.app.state.workflow_limits
    return limits


@router.post("", status_code=HTTPStatus.ACCEPTED)
def create_run(
    data: RunCreate,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    limits: Annotated[WorkflowLimits, Depends(get_limits)],
    publisher: PublisherDep,
    background: BackgroundTasks,
) -> RunResponse:
    """Request an action. Sending the same form again returns the same request."""
    limits.count_request(actor)
    run = requests.submit(session, actor, data)
    background.add_task(publisher.publish_run, actor.tenant_id, run.id)
    return run


@router.get("")
def list_runs(
    page: PageDep,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    view: RunView = RunView.MINE,
) -> Page[RunSummary]:
    """`to_decide` lists what the caller can approve or reject now."""
    return requests.list_runs(session, actor, view, page)


@router.get("/{run_id}")
def get_run(run_id: UUID, session: SessionDep, actor: SelectedTenantActorDep) -> RunResponse:
    return requests.get_run(session, actor, run_id)


@router.post("/{run_id}/approve")
def approve_run(
    run_id: UUID,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    publisher: PublisherDep,
    background: BackgroundTasks,
) -> RunResponse:
    """Approve someone else's request. It is sent shortly afterwards."""
    run = decisions.approve(session, actor, run_id)
    background.add_task(publisher.publish_run, actor.tenant_id, run_id)
    return run


@router.post("/{run_id}/reject")
def reject_run(run_id: UUID, session: SessionDep, actor: SelectedTenantActorDep) -> RunResponse:
    return decisions.reject(session, actor, run_id)


@router.post("/{run_id}/cancel")
def cancel_run(run_id: UUID, session: SessionDep, actor: SelectedTenantActorDep) -> RunResponse:
    """Withdraw one's own request while it waits for approval."""
    return decisions.cancel(session, actor, run_id)


@router.post("/{run_id}/check")
def check_run(
    run_id: UUID,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    publisher: PublisherDep,
    background: BackgroundTasks,
) -> RunResponse:
    """Look again for the ticket of an unclear request. It is created if it is missing."""
    run = decisions.check_again(session, actor, run_id)
    background.add_task(publisher.publish_run, actor.tenant_id, run_id)
    return run
