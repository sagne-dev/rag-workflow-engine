"""Embeddings computed locally, for development and tests without an API key.

Texts that share words get similar vectors. It understands no meaning, so it is
refused in production.
"""

import hashlib
import math
import re
from collections.abc import Sequence

from app.modules.llm.embeddings import EMBEDDING_DIMENSIONS, EmbeddingResult


class FakeEmbeddings:
    name = "fake"
    model = "shared-words-v1"

    def embed(self, texts: Sequence[str], *, is_question: bool = False) -> EmbeddingResult:
        words = [re.findall(r"\w+", text.lower()) for text in texts]
        return EmbeddingResult(
            vectors=[_vector(item) for item in words], input_tokens=sum(map(len, words))
        )


def _vector(words: Sequence[str]) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in words:
        position = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4]) % len(vector)
        vector[position] += 1.0
    length = math.hypot(*vector)
    if length == 0:
        vector[0] = length = 1.0
    return [value / length for value in vector]
