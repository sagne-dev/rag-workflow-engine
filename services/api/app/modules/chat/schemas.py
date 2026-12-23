"""Request and response shapes for questions and conversations."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.chat.models import MessageRole, Outcome
from app.modules.retrieval.schemas import QuestionText


class QuestionRequest(BaseModel):
    question: QuestionText
    conversation_id: UUID | None = None  # Unset starts a new conversation.


class CitationResponse(BaseModel):
    document_id: UUID
    filename: str
    page_number: int | None
    quote: str


class PartResponse(BaseModel):
    """A question, or one statement of an answer with the quotes behind it."""

    text: str
    citations: list[CitationResponse]
    source_deleted: bool


class MessageResponse(BaseModel):
    id: UUID
    role: MessageRole
    outcome: Outcome | None
    parts: list[PartResponse]
    created_at: datetime


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse]


class AnswerResponse(BaseModel):
    conversation_id: UUID
    answer: MessageResponse
