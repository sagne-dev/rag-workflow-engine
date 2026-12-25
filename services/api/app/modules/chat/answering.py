"""Answers a question from passages, accepting only answers whose quotes are real."""

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass

from app.modules.chat.citations import Statement, UnverifiedAnswerError, verify
from app.modules.chat.models import Outcome
from app.modules.chat.prompts import ANSWER_INSTRUCTIONS, AnswerReply, answer_prompt
from app.modules.llm.chat import (
    ChatLimitReachedError,
    ChatProvider,
    ChatReplyUnusableError,
    ChatUnavailableError,
)
from app.modules.llm.exceptions import AIUnavailableError
from app.modules.llm.model_calls import ModelCall, log_unavailable, milliseconds_since
from app.modules.retrieval.schemas import Passage

logger = logging.getLogger(__name__)

_ATTEMPTS = 2


@dataclass(frozen=True, slots=True)
class Answer:
    outcome: Outcome
    statements: tuple[Statement, ...] = ()
    calls: tuple[ModelCall, ...] = ()


@dataclass(frozen=True, slots=True)
class Answerer:
    chat: ChatProvider

    def answer(self, question: str, passages: Sequence[Passage]) -> Answer:
        """Ask the provider. Call outside a transaction: this can take a minute."""
        if not passages:
            return Answer(Outcome.NOT_FOUND)
        calls: list[ModelCall] = []
        for attempt in range(_ATTEMPTS):
            started = time.perf_counter()
            reply: AnswerReply | None = None
            try:
                result = self.chat.ask(
                    instructions=ANSWER_INSTRUCTIONS,
                    prompt=answer_prompt(question, passages, is_retry=attempt > 0),
                    reply_format=AnswerReply,
                )
                reply = result.reply
                tokens = result.input_tokens, result.output_tokens
            except ChatReplyUnusableError as exc:
                logger.warning("AI reply unusable", extra={"error_code": exc.reason})
                tokens = exc.input_tokens, exc.output_tokens
            except ChatUnavailableError as exc:
                log_unavailable(exc)
                if not calls:
                    raise AIUnavailableError(
                        limit_reached=isinstance(exc, ChatLimitReachedError)
                    ) from exc
                break  # Keep the record of the attempt that was already paid for.
            calls.append(ModelCall("answer", *tokens, milliseconds_since(started)))
            if reply is None:
                continue
            try:
                statements = verify(reply, passages)
            except UnverifiedAnswerError:
                logger.warning("AI answer rejected", extra={"error_code": "unverified"})
                continue
            outcome = Outcome.ANSWERED if statements else Outcome.NOT_FOUND
            return Answer(outcome, statements, tuple(calls))
        return Answer(Outcome.UNVERIFIED, calls=tuple(calls))
