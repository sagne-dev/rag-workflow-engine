"""AI use and costs of the organization named in the X-Tenant-ID header."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import SelectedTenantActorDep, SessionDep
from app.core.pagination import Page, PageDep
from app.modules.usage import reports
from app.modules.usage.reports import UsageReports
from app.modules.usage.schemas import Month, UsageEvent, UsageSummary

router = APIRouter(prefix="/usage", tags=["usage"])


def get_reports(request: Request) -> UsageReports:
    usage_reports: UsageReports = request.app.state.usage_reports
    return usage_reports


@router.get("/summary")
def get_summary(
    session: SessionDep,
    actor: SelectedTenantActorDep,
    usage_reports: Annotated[UsageReports, Depends(get_reports)],
    month: Month | None = None,
) -> UsageSummary:
    """One month's use, estimated cost and budget. Without `month`, the current one."""
    return usage_reports.summary(session, actor, month)


@router.get("/events")
def list_events(
    page: PageDep,
    session: SessionDep,
    actor: SelectedTenantActorDep,
    month: Month | None = None,
) -> Page[UsageEvent]:
    """Each request to an AI provider, newest first, without who caused it."""
    return reports.list_events(session, actor, month, page)
