"""What the operator needs to notice in time: waiting jobs, spending and disk space.

Measured by the API, so that a worker or scheduler that has stopped is noticed too.
"""

import logging
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from opentelemetry import metrics
from opentelemetry.metrics import CallbackOptions, Observation

from app.infrastructure.database.session import Database
from app.infrastructure.queue.backlog import Backlog
from app.modules.ingestion import jobs as ingestion_jobs
from app.modules.usage import repository as usage
from app.modules.usage.budget import Budget, month_start
from app.modules.workflows import jobs as workflow_jobs

logger = logging.getLogger(__name__)

type _Measure = Callable[[], Iterable[Observation]]


@dataclass(frozen=True, slots=True)
class Gauges:
    database: Database
    budget: Budget
    storage_path: Path

    def register(self) -> None:
        meter = metrics.get_meter("app")
        for name, unit, measure in (
            ("app.jobs.due", "{job}", self.due_jobs),
            ("app.jobs.oldest_wait", "s", self.oldest_wait),
            ("app.ai.budget.used", "1", self.budget_used),
            ("app.disk.used", "1", self.disk_used),
        ):
            meter.create_observable_gauge(name, callbacks=[_safely(measure)], unit=unit)

    def due_jobs(self) -> Iterable[Observation]:
        return [Observation(item.due, {"kind": kind}) for kind, item in self._backlogs()]

    def oldest_wait(self) -> Iterable[Observation]:
        return [Observation(item.oldest_seconds, {"kind": kind}) for kind, item in self._backlogs()]

    def budget_used(self) -> Iterable[Observation]:
        """The share of the budget for all organizations together."""
        total = self.budget.total_nano_usd
        if total is None:
            return []
        with self.database.transaction() as session:
            spent = usage.total_since(session, month_start(datetime.now(UTC)))
        return [Observation(spent / total if total else 1)]

    def disk_used(self) -> Iterable[Observation]:
        disk = shutil.disk_usage(self.storage_path)
        return [Observation(1 - disk.free / disk.total)]

    def _backlogs(self) -> list[tuple[str, Backlog]]:
        with self.database.transaction() as session:
            return [
                ("ingestion", ingestion_jobs.backlog(session)),
                ("workflow", workflow_jobs.backlog(session)),
            ]


def _safely(measure: _Measure) -> Callable[[CallbackOptions], Iterable[Observation]]:
    def callback(_: CallbackOptions) -> Iterable[Observation]:
        try:
            return measure()
        except Exception as exc:
            logger.warning("Measuring failed", extra={"error_type": type(exc).__name__})
            return []

    return callback
