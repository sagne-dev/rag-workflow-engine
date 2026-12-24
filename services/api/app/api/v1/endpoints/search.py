"""Search in the documents of the organization named in the X-Tenant-ID header."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import TenantAccessDep
from app.core.permissions import Permission
from app.modules.chat.limits import ChatLimits
from app.modules.retrieval.schemas import SearchRequest, SearchResponse
from app.modules.retrieval.search import Searcher
from app.modules.usage.budget import Budget

router = APIRouter(prefix="/search", tags=["search"])


def get_searcher(request: Request) -> Searcher:
    searcher: Searcher = request.app.state.searcher
    return searcher


def get_chat_limits(request: Request) -> ChatLimits:
    limits: ChatLimits = request.app.state.chat_limits
    return limits


def get_budget(request: Request) -> Budget:
    budget: Budget = request.app.state.budget
    return budget


@router.post("")
def search(
    body: SearchRequest,
    access: TenantAccessDep,
    searcher: Annotated[Searcher, Depends(get_searcher)],
    limits: Annotated[ChatLimits, Depends(get_chat_limits)],
    budget: Annotated[Budget, Depends(get_budget)],
) -> SearchResponse:
    """The passages that best match a text, best first."""
    with access.transaction() as (session, actor):
        actor.require(Permission.CHAT_USE)
        budget.require(session, actor.tenant_id)
    limits.check_text(body.query)
    limits.count_search(actor)
    query = searcher.prepare(body.query)
    with access.transaction() as (session, actor):
        actor.require(Permission.CHAT_USE)
        return SearchResponse(items=searcher.find(session, actor, query, limit=body.limit))
