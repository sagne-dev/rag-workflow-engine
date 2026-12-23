"""Answers a question from passages, accepting only answers whose quotes are real."""

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass

from app.modules.chat.citations import Statement, UnverifiedAnswerError, verify
from app.modules.chat.models import Outcome
from app.modules.chat.prompts import ANSWER_INSTRUCTIONS, AnswerReply, answer_prompt
from app.modules.llm.chat import (
    ChatProvider,
    ChatReplyUnusableError,
    ChatUnavailableError,
)
from app.modules.llm.exceptions import AIUnavailableError
from app.modules.retrieval.schemas import Passage

logger = logging.getLogger(__name__)

_ATTEMPTS = 2


@dataclass(frozen=True, slots=True)
class ModelCall:
    """What one request to the provider cost."""

    operation: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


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
                    raise AIUnavailableError from exc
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


def log_unavailable(exc: ChatUnavailableError) -> None:
    """Name the cause for operators. Its message may contain document text, so omit it."""
    logger.warning(
        "AI provider unavailable", extra={"error_type": type(exc.__cause__ or exc).__name__}
    )


def milliseconds_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
