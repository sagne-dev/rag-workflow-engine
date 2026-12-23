"""Reading, saving and deleting private conversations."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from uuid import UUID, uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParams
from app.core.permissions import Permission, TenantActor
from app.modules.chat import repository
from app.modules.chat.answering import Answer
from app.modules.chat.exceptions import (
    ConversationFullError,
    ConversationNotFoundError,
    SourceDeletedError,
)
from app.modules.chat.follow_up import Exchange
from app.modules.chat.models import Conversation, Message, MessageCitation, MessageRole
from app.modules.chat.schemas import (
    AnswerResponse,
    CitationResponse,
    ConversationDetailResponse,
    ConversationResponse,
    MessageResponse,
    PartResponse,
)
from app.modules.documents import repository as documents

MAX_MESSAGES = 200  # A question and its answer are two.
_TITLE_CHARS = 80
_CONTEXT_MESSAGES = 6


def list_conversations(
    session: Session, actor: TenantActor, page: PageParams
) -> Page[ConversationResponse]:
    actor.require(Permission.CHAT_USE)
    rows, total = repository.list_page(session, actor, page)
    return Page(
        items=[ConversationResponse.model_validate(row) for row in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


def get_conversation(
    session: Session, actor: TenantActor, conversation_id: UUID
) -> ConversationDetailResponse:
    actor.require(Permission.CHAT_USE)
    conversation = _require(session, actor, conversation_id)
    messages = repository.last_messages(session, conversation)
    citations = repository.citations(session, messages)
    filenames = documents.filenames(
        session, tenant_id=actor.tenant_id, document_ids={item.document_id for item in citations}
    )
    return ConversationDetailResponse(
        **ConversationResponse.model_validate(conversation).model_dump(),
        messages=_present(messages, citations, filenames),
    )


def delete_conversation(session: Session, actor: TenantActor, conversation_id: UUID) -> None:
    """Permanent. The database deletes the messages and quotes with it."""
    actor.require(Permission.CHAT_USE)
    session.delete(_require(session, actor, conversation_id, lock=True))


def recent_exchanges(session: Session, actor: TenantActor, conversation_id: UUID) -> list[Exchange]:
    """What a follow-up question may refer to, oldest first."""
    conversation = _require(session, actor, conversation_id)
    if repository.count_messages(session, conversation) >= MAX_MESSAGES:
        raise ConversationFullError
    messages = repository.last_messages(session, conversation, limit=_CONTEXT_MESSAGES)
    texts = [" ".join(part["text"] for part in message.parts) for message in messages]
    return [
        Exchange(question, answer) for question, answer in zip(texts[::2], texts[1::2], strict=True)
    ]


def save_exchange(
    session: Session,
    actor: TenantActor,
    *,
    conversation_id: UUID | None,
    question: str,
    answer: Answer,
) -> AnswerResponse:
    """Store a question with its answer, unless its conversation or a source has gone."""
    if conversation_id is None:
        conversation = Conversation(
            id=uuid4(),
            tenant_id=actor.tenant_id,
            user_id=actor.user_id,
            title=" ".join(question.split())[:_TITLE_CHARS],
        )
        session.add(conversation)
        position = 0
    else:
        # Locked so that two questions at once get different positions.
        conversation = _require(session, actor, conversation_id, lock=True)
        position = repository.count_messages(session, conversation)
        if position >= MAX_MESSAGES:
            raise ConversationFullError
        conversation.updated_at = func.now()

    cited = {item.document_id for part in answer.statements for item in part.citations}
    filenames = documents.filenames(
        session, tenant_id=actor.tenant_id, document_ids=cited, keep=True
    )
    if filenames.keys() != cited:
        raise SourceDeletedError

    asked = Message(
        tenant_id=actor.tenant_id,
        conversation_id=conversation.id,
        position=position,
        role=MessageRole.USER,
        parts=[{"text": question, "citations": 0}],
    )
    answered = Message(
        id=uuid4(),
        tenant_id=actor.tenant_id,
        conversation_id=conversation.id,
        position=position + 1,
        role=MessageRole.ASSISTANT,
        outcome=answer.outcome,
        parts=[{"text": part.text, "citations": len(part.citations)} for part in answer.statements],
    )
    pairs = [
        (index, item) for index, part in enumerate(answer.statements) for item in part.citations
    ]
    citations = [
        MessageCitation(
            message_id=answered.id,
            position=number,
            tenant_id=actor.tenant_id,
            part_index=index,
            document_id=item.document_id,
            page_number=item.page_number,
            quote=item.quote,
        )
        for number, (index, item) in enumerate(pairs)
    ]
    # Row-level security accepts a row only once its parent exists.
    for rows in ([asked, answered], citations):
        session.add_all(rows)
        session.flush()
    [response] = _present([answered], citations, filenames)
    return AnswerResponse(conversation_id=conversation.id, answer=response)


def _require(
    session: Session, actor: TenantActor, conversation_id: UUID, *, lock: bool = False
) -> Conversation:
    conversation = repository.get(session, actor, conversation_id, lock=lock)
    if conversation is None:
        raise ConversationNotFoundError
    return conversation


def _present(
    messages: Sequence[Message],
    citations: Sequence[MessageCitation],
    filenames: Mapping[UUID, str],
) -> list[MessageResponse]:
    """Join messages with their quotes. Quotes of a document being deleted are left out."""
    quotes: defaultdict[tuple[UUID, int], list[CitationResponse]] = defaultdict(list)
    for item in citations:
        if (filename := filenames.get(item.document_id)) is not None:
            quotes[item.message_id, item.part_index].append(
                CitationResponse(
                    document_id=item.document_id,
                    filename=filename,
                    page_number=item.page_number,
                    quote=item.quote,
                )
            )
    return [
        MessageResponse(
            id=message.id,
            role=message.role,
            outcome=message.outcome,
            parts=[
                PartResponse(
                    text=part["text"],
                    citations=quotes[message.id, index],
                    source_deleted=len(quotes[message.id, index]) < part["citations"],
                )
                for index, part in enumerate(message.parts)
            ],
            created_at=message.created_at,
        )
        for message in messages
    ]
