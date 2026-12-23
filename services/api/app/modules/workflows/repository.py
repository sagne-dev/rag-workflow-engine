"""Persistence for workflow settings and requests."""

from collections.abc import Collection, Mapping, Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, Row, func, select
from sqlalchemy.orm import Session

from app.core.pagination import PageParams
from app.modules.identity.models import User
from app.modules.workflows.models import WorkflowRun, WorkflowSettings
from app.modules.workflows.status import RunStatus


def get_settings(session: Session, *, tenant_id: UUID, action: str) -> WorkflowSettings:
    """The stored settings, or the safe defaults of an action that was never set up."""
    query = select(WorkflowSettings).where(
        WorkflowSettings.tenant_id == tenant_id, WorkflowSettings.action == action
    )
    return session.scalars(query).one_or_none() or WorkflowSettings(
        tenant_id=tenant_id,
        action=action,
        integration_id=None,
        approval_required=True,
        admins_can_approve=False,
    )


def all_settings(session: Session, tenant_id: UUID) -> Mapping[str, WorkflowSettings]:
    query = select(WorkflowSettings).where(WorkflowSettings.tenant_id == tenant_id)
    return {row.action: row for row in session.scalars(query)}


def find_by_key(
    session: Session, *, tenant_id: UUID, user_id: UUID, key: UUID
) -> WorkflowRun | None:
    query = select(WorkflowRun).where(
        WorkflowRun.tenant_id == tenant_id,
        WorkflowRun.requested_by == user_id,
        WorkflowRun.idempotency_key == key,
    )
    return session.scalars(query).one_or_none()


def get(
    session: Session, *, tenant_id: UUID, run_id: UUID, lock: bool = False
) -> WorkflowRun | None:
    query = select(WorkflowRun).where(WorkflowRun.tenant_id == tenant_id, WorkflowRun.id == run_id)
    return session.scalars(query.with_for_update() if lock else query).one_or_none()


def people(session: Session, run: WorkflowRun) -> Mapping[UUID, User]:
    """Requester and decider, as far as they are still members."""
    ids = [run.requested_by, *([run.decided_by] if run.decided_by else [])]
    return {user.id: user for user in session.scalars(select(User).where(User.id.in_(ids)))}


def list_page(
    session: Session,
    *,
    tenant_id: UUID,
    conditions: Collection[ColumnElement[bool]],
    page: PageParams,
) -> tuple[Sequence[Row[WorkflowRun, User]], int]:
    where = (WorkflowRun.tenant_id == tenant_id, *conditions)
    rows = session.execute(
        select(WorkflowRun, User)
        .outerjoin(User, User.id == WorkflowRun.requested_by)
        .where(*where)
        .order_by(WorkflowRun.created_at.desc(), WorkflowRun.id)
        .limit(page.limit)
        .offset(page.offset)
    ).all()
    total = session.scalar(select(func.count(WorkflowRun.id)).where(*where)) or 0
    return rows, total


def requested_by(user_id: UUID) -> ColumnElement[bool]:
    return WorkflowRun.requested_by == user_id


def awaiting_decision(user_id: UUID, actions: Collection[str]) -> list[ColumnElement[bool]]:
    """Requests about which this user, allowed to decide on `actions`, can decide now."""
    return [
        WorkflowRun.status == RunStatus.WAITING,
        WorkflowRun.expires_at > func.now(),
        WorkflowRun.requested_by != user_id,
        WorkflowRun.action.in_(actions),
    ]
