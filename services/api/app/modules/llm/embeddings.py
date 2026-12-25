"""What the application needs from an embedding provider, whoever supplies it."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

# Fixed by the database column. Changing it needs a migration and re-embedding.
EMBEDDING_DIMENSIONS = 1536


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vectors: Sequence[Sequence[float]]
    input_tokens: int


class EmbeddingProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def model(self) -> str: ...

    def embed(self, texts: Sequence[str], *, is_question: bool = False) -> EmbeddingResult:
        """Return one vector per text, in order. Some models treat questions differently."""
        ...


class EmbeddingUnavailableError(Exception):
    """A temporary failure: timeout, rate limit or provider outage."""


class EmbeddingLimitReachedError(EmbeddingUnavailableError):
    """The provider accepts no more requests for now."""


class EmbeddingRejectedError(Exception):
    """The provider refused the request; repeating it unchanged cannot help."""
