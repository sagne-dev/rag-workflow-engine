"""Answers one question from start to finish."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import BoundedSemaphore

from app.core.errors import AppError
from app.core.permissions import Permission
from app.modules.chat import model_calls, service
from app.modules.chat.answering import Answerer
from app.modules.chat.exceptions import AssistantBusyError
from app.modules.chat.follow_up import Exchange, FollowUpRewriter
from app.modules.chat.limits import ChatLimits
from app.modules.chat.model_calls import ModelCall
from app.modules.chat.schemas import AnswerResponse, QuestionRequest
from app.modules.llm.chat import ChatProvider
from app.modules.retrieval.search import Searcher
from app.modules.tenants.access import TenantAccess

_PASSAGES = 8
# Each waiting question occupies one of the 40 threads that serve all requests. Without
# this limit, a slow AI provider would also stop uploads and health checks.
_CONCURRENT_QUESTIONS = 20


def _question_slots() -> BoundedSemaphore:
    return BoundedSemaphore(_CONCURRENT_QUESTIONS)


@dataclass(frozen=True, slots=True)
class Assistant:
    chat: ChatProvider
    searcher: Searcher
    limits: ChatLimits
    slots: BoundedSemaphore = field(default_factory=_question_slots)

    def ask(self, access: TenantAccess, request: QuestionRequest) -> AnswerResponse:
        """No database connection is held while waiting for the AI provider.

        Every transaction checks the membership again, so someone removed meanwhile
        gets nothing.
        """
        earlier: list[Exchange] = []
        with access.transaction() as (session, actor):
            actor.require(Permission.CHAT_USE)
            if request.conversation_id is not None:
                earlier = service.recent_exchanges(session, actor, request.conversation_id)
        self.limits.check_text(request.question)

        with self._slot():
            self.limits.count_question(actor)
            question, calls = request.question, list[ModelCall]()
            if earlier:
                rewriter = FollowUpRewriter(self.chat, self.limits.max_question_chars)
                question, call = rewriter.rewrite(question, earlier)
                calls.append(call)
            query = self.searcher.prepare(question)
            with access.transaction() as (session, actor):
                actor.require(Permission.CHAT_USE)
                model_calls.record(session, actor, self.chat, calls)
                passages = self.searcher.find(session, actor, query, limit=_PASSAGES)
            answer = Answerer(self.chat).answer(question, passages)

        failure: AppError | None = None
        with access.transaction() as (session, actor):
            actor.require(Permission.CHAT_USE)
            model_calls.record(session, actor, self.chat, answer.calls)
            try:
                with session.begin_nested():
                    return service.save_exchange(
                        session,
                        actor,
                        conversation_id=request.conversation_id,
                        question=request.question,
                        answer=answer,
                    )
            except AppError as exc:
                failure = exc
        # Raised only now, because raising earlier would undo the record of the cost.
        raise failure

    @contextmanager
    def _slot(self) -> Iterator[None]:
        if not self.slots.acquire(blocking=False):
            raise AssistantBusyError
        try:
            yield
        finally:
            self.slots.release()
