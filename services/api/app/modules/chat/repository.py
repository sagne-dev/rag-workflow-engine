"""Persistence for conversations. Every query is limited to one user's own."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.pagination import PageParams
from app.core.permissions import TenantActor
from app.modules.chat.models import Conversation, Message, MessageCitation


def _own(actor: TenantActor) -> Select[Conversation]:
    return select(Conversation).where(
        Conversation.tenant_id == actor.tenant_id, Conversation.user_id == actor.user_id
    )


def get(
    session: Session, actor: TenantActor, conversation_id: UUID, *, lock: bool = False
) -> Conversation | None:
    query = _own(actor).where(Conversation.id == conversation_id)
    return session.scalars(query.with_for_update() if lock else query).one_or_none()


def list_page(
    session: Session, actor: TenantActor, page: PageParams
) -> tuple[Sequence[Conversation], int]:
    query = _own(actor)
    rows = session.scalars(
        query.order_by(Conversation.updated_at.desc(), Conversation.id)
        .limit(page.limit)
        .offset(page.offset)
    ).all()
    total = session.scalar(query.with_only_columns(func.count(Conversation.id))) or 0
    return rows, total


def count_messages(session: Session, conversation: Conversation) -> int:
    query = select(func.count(Message.id)).where(
        Message.tenant_id == conversation.tenant_id, Message.conversation_id == conversation.id
    )
    return session.scalar(query) or 0


def last_messages(
    session: Session, conversation: Conversation, *, limit: int | None = None
) -> list[Message]:
    """The newest messages, oldest first."""
    query = (
        select(Message)
        .where(
            Message.tenant_id == conversation.tenant_id, Message.conversation_id == conversation.id
        )
        .order_by(Message.position.desc())
        .limit(limit)
    )
    return list(reversed(session.scalars(query).all()))


def citations(session: Session, messages: Sequence[Message]) -> Sequence[MessageCitation]:
    query = (
        select(MessageCitation)
        .where(MessageCitation.message_id.in_([message.id for message in messages]))
        .order_by(MessageCitation.message_id, MessageCitation.position)
    )
    return session.scalars(query).all()
