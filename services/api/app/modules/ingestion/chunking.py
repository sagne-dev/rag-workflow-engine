"""Splits pages into overlapping chunks that end at natural breaks."""

import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from app.modules.ingestion.extraction import Page

CHUNK_CHARS = 2000
OVERLAP_CHARS = 200
_BREAKS = ("\n\n", "\n", ". ", "? ", "! ", "。", " ")


@dataclass(frozen=True, slots=True)
class Chunk:
    page_number: int | None
    content: str
    content_hash: str


def split_pages(pages: Iterable[Page]) -> list[Chunk]:
    """Chunks never cross pages, so each one can be cited by a single page number."""
    return [
        Chunk(page.number, content, hashlib.sha256(content.encode()).hexdigest())
        for page in pages
        for content in split_text(page.text)
    ]


def split_text(
    text: str, *, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS
) -> Iterator[str]:
    start = 0
    while start < len(text):
        end = _find_end(text, start, size)
        if content := text[start:end].strip():
            yield content
        if end == len(text):
            return
        # Begin the overlap at a word. `end` is past the middle, so this advances.
        space = text.find(" ", end - overlap, end)
        start = space + 1 if space != -1 else end - overlap


def _find_end(text: str, start: int, size: int) -> int:
    limit = start + size
    if limit >= len(text):
        return len(text)
    for separator in _BREAKS:
        position = text.rfind(separator, start + size // 2, limit)
        if position != -1:
            return position + len(separator)
    return limit
