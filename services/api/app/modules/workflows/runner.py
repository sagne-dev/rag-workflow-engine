"""Carries out one request, and makes sure it is not carried out twice.

Ticket systems do not recognize repeated requests. So the time of sending is saved
first; a run that finds one looks for the ticket before it sends anything. No database
connection is held while the other system is asked.
"""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.permissions import Permission, TenantActor
from app.core.telemetry import count_job
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.queue.timing import retry_delay
from app.modules.audit import service as audit
from app.modules.audit.service import AuditAction
from app.modules.integrations import repository as integrations
from app.modules.integrations.connector import Connector
from app.modules.integrations.models import Integration
from app.modules.integrations.tickets import (
    CreatedTicket,
    Ticket,
    TicketRefusedError,
    TicketSystem,
    TicketSystemBusyError,
)
from app.modules.tenants import repository as tenants
from app.modules.workflows import jobs, repository
from app.modules.workflows.exceptions import ClaimLostError, RunFailedError
from app.modules.workflows.jobs import Claim
from app.modules.workflows.models import WorkflowRun
from app.modules.workflows.status import RunStatus

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 6
# Gives a ticket time to appear in the other system's list.
LOOK_AFTER = timedelta(minutes=1)
# GitHub asks for a second between requests that create something.
_SPACING = timedelta(seconds=1)
_LONGEST_WAIT = timedelta(seconds=5)
_LONGEST_PAUSE = timedelta(hours=2)
# Allows for clocks that differ.
_LOOK_BACK = timedelta(minutes=5)


@dataclass(frozen=True, slots=True)
class WorkflowRunner:
    database: Database
    connector: Connector
    pause: Callable[[float], None] = time.sleep

    def process(self, tenant_id: UUID, run_id: UUID) -> None:
        """Do the request's waiting work, if any. Safe to call repeatedly."""
        started = self._start(tenant_id, run_id)
        if started is None:
            return
        claim, run, integration = started
        log = {"run_id": str(run_id)}
        try:
            if claim.attempts > MAX_ATTEMPTS:  # Earlier runs died without reporting.
                self._give_up(claim)
                return
            ticket = self._look_or_create(claim, run, integration)
            self._succeed(claim, ticket)
            count_job("request", "done")
        except ClaimLostError:
            logger.info("Job was superseded", extra=log)
        except RunFailedError as exc:
            logger.warning("Request failed", extra={**log, "error_code": exc.code})
            count_job("request", exc.code)
            self._settle(claim, RunStatus.FAILED, exc.code)
        except _UncertainError as exc:
            logger.warning("Request unclear", extra={**log, "error_code": exc.code})
            count_job("request", exc.code)
            self._settle(claim, RunStatus.UNCLEAR, exc.code)
        except Exception as exc:
            # The type only: a message could quote the request or a token.
            cause = type(exc.__cause__ or exc).__name__
            logger.warning("Job will be retried", extra={**log, "error_type": cause})
            count_job("request", "interrupted")
            self._retry(claim, exc.retry_after if isinstance(exc, TicketSystemBusyError) else 0)

    def _start(
        self, tenant_id: UUID, run_id: UUID
    ) -> tuple[Claim, WorkflowRun, Integration | None] | None:
        with self.database.transaction() as session:
            set_tenant_context(session, tenant_id)
            run = repository.get(session, tenant_id=tenant_id, run_id=run_id, lock=True)
            claim = jobs.claim(session, tenant_id=tenant_id, run_id=run_id)
            if run is None or claim is None:
                return None
            if run.status is RunStatus.WAITING:  # Its job falls due when time is up.
                run.become(RunStatus.EXPIRED)
                jobs.finish(session, claim)
                _audit(session, run, AuditAction.WORKFLOW_EXPIRED)
                return None
            if run.status is RunStatus.QUEUED:
                run.become(RunStatus.RUNNING)
            integration = run.integration_id and integrations.get(
                session, tenant_id=tenant_id, integration_id=run.integration_id
            )
        return claim, run, integration or None

    @contextmanager
    def _owned(self, claim: Claim) -> Iterator[tuple[Session, WorkflowRun]]:
        """A transaction in which this run still owns the job."""
        with self.database.transaction() as session:
            set_tenant_context(session, claim.tenant_id)
            run = repository.get(session, tenant_id=claim.tenant_id, run_id=claim.run_id, lock=True)
            jobs.verify(session, claim)
            if run is None:
                raise ClaimLostError
            yield session, run

    def _look_or_create(
        self, claim: Claim, run: WorkflowRun, integration: Integration | None
    ) -> CreatedTicket:
        mark = str(run.id)
        if run.sent_at is not None:
            found = self._look(integration, mark, run.sent_at)
            if found is not None:
                return found
        if integration is None:
            raise RunFailedError("DESTINATION_CHANGED")
        try:
            system = self.connector.connect(integration)
            self._take_turn(claim, integration)
            first_time = self._allow_sending(claim)
            try:
                return system.create(Ticket.model_validate(run.ticket), mark)
            except TicketSystemBusyError as exc:
                self._hold_back(claim, integration, exc.retry_after, was_marked=first_time)
                raise
        except TicketRefusedError as exc:
            raise RunFailedError(exc.code) from None

    def _look(
        self, integration: Integration | None, mark: str, sent_at: datetime
    ) -> CreatedTicket | None:
        """A refusal here says nothing about whether the ticket exists."""
        if integration is None:
            raise _UncertainError("CONNECTION_REMOVED")
        try:
            system: TicketSystem = self.connector.connect(integration)
            return system.find(mark, sent_at - _LOOK_BACK)
        except TicketRefusedError as exc:
            raise _UncertainError(exc.code) from None

    def _take_turn(self, claim: Claim, integration: Integration) -> None:
        """Wait until this connection may be used again, shared by all workers."""
        with self.database.transaction() as session:
            set_tenant_context(session, claim.tenant_id)
            now, turn = session.execute(
                select(
                    func.clock_timestamp(),
                    func.greatest(Integration.next_send_at, func.clock_timestamp()),
                )
                .where(Integration.id == integration.id)
                .with_for_update()
            ).one_or_none() or (None, None)
            if now is None or turn is None:
                raise RunFailedError("DESTINATION_CHANGED")
            wait: timedelta = turn - now
            if wait > _LONGEST_WAIT:
                raise TicketSystemBusyError(wait.total_seconds())
            session.execute(
                update(Integration)
                .where(Integration.id == integration.id)
                .values(next_send_at=turn + _SPACING)
            )
        self.pause(wait.total_seconds())

    def _allow_sending(self, claim: Claim) -> bool:
        """Check once more that this may be done, then save that it is being done.

        Returns whether this is the first time.
        """
        with self._owned(claim) as (session, run):
            role = tenants.find_active_role(
                session, tenant_id=run.tenant_id, user_id=run.requested_by
            )
            if role is None or not TenantActor(run.tenant_id, run.requested_by, role).can(
                Permission.WORKFLOWS_REQUEST
            ):
                raise RunFailedError("REQUESTER_NOT_ALLOWED")
            settings = repository.get_settings(session, tenant_id=run.tenant_id, action=run.action)
            if run.integration_id is None or run.integration_id != settings.integration_id:
                raise RunFailedError("DESTINATION_CHANGED")
            if run.sent_at is not None:
                return False
            run.sent_at = session.scalar(select(func.clock_timestamp()))
            return True

    def _hold_back(
        self, claim: Claim, integration: Integration, seconds: float, *, was_marked: bool
    ) -> None:
        """The system refused for now, so nothing was created."""
        until = func.clock_timestamp() + min(timedelta(seconds=seconds), _LONGEST_PAUSE)
        with self.database.transaction() as session:
            set_tenant_context(session, claim.tenant_id)
            session.execute(
                update(Integration)
                .where(Integration.id == integration.id)
                .values(next_send_at=func.greatest(Integration.next_send_at, until))
            )
        if was_marked:
            with self._owned(claim) as (_, run):
                run.sent_at = None

    def _succeed(self, claim: Claim, ticket: CreatedTicket) -> None:
        with self._owned(claim) as (session, run):
            run.external_id = ticket.id
            run.external_url = ticket.url
            run.become(RunStatus.SUCCEEDED)
            jobs.finish(session, claim)
            _audit(session, run, AuditAction.WORKFLOW_SUCCEEDED)

    def _settle(self, claim: Claim, status: RunStatus, code: str) -> None:
        try:
            with self._owned(claim) as (session, run):
                run.become(status, code)
                jobs.finish(session, claim)
                event = (
                    AuditAction.WORKFLOW_UNCLEAR
                    if status is RunStatus.UNCLEAR
                    else AuditAction.WORKFLOW_FAILED
                )
                _audit(session, run, event, {"error_code": code})
        except ClaimLostError:
            logger.info("Job was superseded", extra={"run_id": str(claim.run_id)})

    def _give_up(self, claim: Claim) -> None:
        with self._owned(claim) as (_, run):
            was_sent = run.sent_at is not None
        self._settle(claim, RunStatus.UNCLEAR if was_sent else RunStatus.FAILED, "NO_ANSWER")

    def _retry(self, claim: Claim, wait_seconds: float) -> None:
        try:
            if claim.attempts >= MAX_ATTEMPTS:
                self._give_up(claim)
                return
            with self._owned(claim) as (session, run):
                asked = min(timedelta(seconds=wait_seconds), _LONGEST_PAUSE)
                least = LOOK_AFTER if run.sent_at is not None else timedelta()
                run.become(RunStatus.QUEUED)
                delay = max(retry_delay(claim.attempts), asked, least)
                jobs.retry_later(session, claim, delay)
        except ClaimLostError:
            logger.info("Job was superseded", extra={"run_id": str(claim.run_id)})


class _UncertainError(Exception):
    """It cannot be found out whether the ticket exists."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _audit(
    session: Session,
    run: WorkflowRun,
    event: AuditAction,
    details: dict[str, str] | None = None,
) -> None:
    """On behalf of the requester, since nobody else is involved at this point."""
    audit.record_for(session, run.tenant_id, run.requested_by, event, run.id, details)
