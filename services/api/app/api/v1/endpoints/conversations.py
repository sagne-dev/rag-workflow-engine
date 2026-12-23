"""The signed-in user's own conversations. Nobody else can see them, not even admins."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import SelectedTenantActorDep, SessionDep
from app.core.pagination import Page, PageDep
from app.modules.chat import service
from app.modules.chat.schemas import ConversationDetailResponse, ConversationResponse

router = APIRouter(prefix="/conversations", tags=["chat"])


@router.get("")
def list_conversations(
    page: PageDep, session: SessionDep, actor: SelectedTenantActorDep
) -> Page[ConversationResponse]:
    """Most recently used first."""
    return service.list_conversations(session, actor, page)


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: UUID, session: SessionDep, actor: SelectedTenantActorDep
) -> ConversationDetailResponse:
    return service.get_conversation(session, actor, conversation_id)


@router.delete("/{conversation_id}", status_code=HTTPStatus.NO_CONTENT)
def delete_conversation(
    conversation_id: UUID, session: SessionDep, actor: SelectedTenantActorDep
) -> None:
    """Delete permanently, with every question, answer and quote."""
    service.delete_conversation(session, actor, conversation_id)
