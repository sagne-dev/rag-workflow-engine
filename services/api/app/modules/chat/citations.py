"""Checks that every statement of an answer is backed by text that really exists."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from app.modules.chat.prompts import AnswerReply, CitationReply, label
from app.modules.retrieval.schemas import Passage

# A shorter quote, such as a single common word, would prove nothing.
_MIN_QUOTE_CHARS = 8
# Models often straighten these. Each maps to one character, so positions still match.
_TYPOGRAPHY = str.maketrans("\u2018\u2019\u201c\u201d\u2010\u2011\u2013\u2014", "''\"\"----")


class UnverifiedAnswerError(Exception):
    """A statement has no citation, or one that does not match the passages."""


@dataclass(frozen=True, slots=True)
class Citation:
    document_id: UUID
    page_number: int | None
    quote: str


@dataclass(frozen=True, slots=True)
class Statement:
    text: str
    citations: tuple[Citation, ...]


def verify(reply: AnswerReply, passages: Sequence[Passage]) -> tuple[Statement, ...]:
    """Return the answer with its proven quotes, or refuse all of it.

    One bad statement spoils the whole answer: dropping it silently could change the
    meaning of the rest.
    """
    by_label = {label(index): passage for index, passage in enumerate(passages)}
    statements = []
    for statement in reply.statements:
        text = statement.text.strip()
        if not text or "\x00" in text or not statement.citations:
            raise UnverifiedAnswerError
        found = [_find(citation, by_label) for citation in statement.citations]
        statements.append(Statement(text, tuple(dict.fromkeys(found))))
    return tuple(statements)


def _find(citation: CitationReply, by_label: dict[str, Passage]) -> Citation:
    passage = by_label.get(citation.source)
    if passage is None:
        raise UnverifiedAnswerError
    content = " ".join(passage.content.split())
    quote = " ".join(citation.quote.split())
    start = content.translate(_TYPOGRAPHY).find(quote.translate(_TYPOGRAPHY))
    if start < 0 or len(quote) < _MIN_QUOTE_CHARS:
        raise UnverifiedAnswerError
    # Keep the document's own characters, not the model's.
    return Citation(passage.document_id, passage.page_number, content[start : start + len(quote)])
