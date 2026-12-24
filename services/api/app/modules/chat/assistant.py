"""Answers one question from start to finish."""

from dataclasses import dataclass, field

from app.core.errors import AppError
from app.core.permissions import Permission
from app.modules.chat import service
from app.modules.chat.answering import Answerer
from app.modules.chat.follow_up import Exchange, FollowUpRewriter
from app.modules.chat.limits import ChatLimits
from app.modules.chat.schemas import AnswerResponse, QuestionRequest
from app.modules.llm import model_calls
from app.modules.llm.chat import ChatProvider
from app.modules.llm.model_calls import ModelCall
from app.modules.llm.slots import ModelSlots
from app.modules.retrieval.search import Searcher
from app.modules.tenants.access import TenantAccess
from app.modules.usage.budget import Budget

_PASSAGES = 8


@dataclass(frozen=True, slots=True)
class Assistant:
    chat: ChatProvider
    searcher: Searcher
    limits: ChatLimits
    budget: Budget
    slots: ModelSlots = field(default_factory=ModelSlots)

    def ask(self, access: TenantAccess, request: QuestionRequest) -> AnswerResponse:
        """No database connection is held while waiting for the AI provider.

        Every transaction checks the membership again, so someone removed meanwhile
        gets nothing.
        """
        earlier: list[Exchange] = []
        with access.transaction() as (session, actor):
            actor.require(Permission.CHAT_USE)
            self.budget.require(session, actor.tenant_id)
            if request.conversation_id is not None:
                earlier = service.recent_exchanges(session, actor, request.conversation_id)
        self.limits.check_text(request.question)

        with self.slots.hold():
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
