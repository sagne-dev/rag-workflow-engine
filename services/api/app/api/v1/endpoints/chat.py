"""Questions about the documents of the organization named in the X-Tenant-ID header."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import TenantAccessDep
from app.modules.chat.assistant import Assistant
from app.modules.chat.schemas import AnswerResponse, QuestionRequest

router = APIRouter(prefix="/chat", tags=["chat"])


def get_assistant(request: Request) -> Assistant:
    assistant: Assistant = request.app.state.assistant
    return assistant


@router.post("/query")
def ask_question(
    body: QuestionRequest,
    access: TenantAccessDep,
    assistant: Annotated[Assistant, Depends(get_assistant)],
) -> AnswerResponse:
    """Answer from the documents, with an exact quote behind every statement.

    Starts a conversation, or continues the one in `conversation_id`. The outcome is
    `answered`, `not_found`, or `unverified` when no answer with real quotes could be
    produced. Can take a minute.
    """
    return assistant.ask(access, body)
