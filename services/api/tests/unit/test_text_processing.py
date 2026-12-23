import subprocess
from collections.abc import Sequence

import pytest

from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.modules.documents.file_check import PDF, TEXT
from app.modules.ingestion.chunking import split_pages, split_text
from app.modules.ingestion.exceptions import IngestionError
from app.modules.ingestion.extraction import Page, clean_text, extract_pages
from app.modules.llm.embeddings import EMBEDDING_DIMENSIONS
from tests.pdf import make_pdf


def test_cleaning_removes_noise_and_keeps_paragraphs() -> None:
    dirty = "\ufeffCafe\u0301\x00  is\topen \r\n\r\n\r\n\r\nNext\ud800 page\f"
    assert clean_text(dirty) == "Caf\u00e9 is open\n\nNext page"


# Unique numbers, so that each chunk is found at exactly one place in the text.
@pytest.mark.parametrize("separator", ["", " ", ". ", "\n\n", "    "])
def test_chunks_cover_the_text_within_the_size_limit(separator: str) -> None:
    text = separator.join(map(str, range(10_000, 12_000)))
    chunks = list(split_text(text, size=500, overlap=50))
    assert all(0 < len(chunk) <= 500 for chunk in chunks)
    position = covered = 0
    for chunk in chunks:
        position = text.index(chunk, position)
        assert not text[covered:position].strip()  # Nothing between chunks is lost.
        covered = max(covered, position + len(chunk))
        position += 1
    assert not text[covered:].strip()


def test_chunks_prefer_sentence_ends_and_overlap() -> None:
    first, second, *_ = split_text("Alpha beta. " * 12, size=100, overlap=20)
    assert first.endswith("beta.")
    assert second.startswith("beta. Alpha")


def test_chunks_never_cross_pages() -> None:
    chunks = split_pages([Page(1, "first"), Page(2, ""), Page(3, "third")])
    assert [(chunk.page_number, chunk.content) for chunk in chunks] == [(1, "first"), (3, "third")]


def test_pdf_pages_are_numbered() -> None:
    pages = extract_pages(make_pdf(["Hello", "", "World"]), PDF, max_pages=3)
    assert pages == [Page(1, "Hello"), Page(2, ""), Page(3, "World")]


def test_pdf_encrypted_without_a_password_is_readable() -> None:
    assert extract_pages(make_pdf(["Hi"], password=""), PDF, max_pages=1)[0].text == "Hi"


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (make_pdf(["secret"], password="pw"), "PDF_ENCRYPTED"),
        (make_pdf(["", ""]), "NO_TEXT_FOUND"),
        (make_pdf(["a", "b", "c"]), "TOO_MANY_PAGES"),
        (b"%PDF-1.7\nnot really a pdf", "PDF_DAMAGED"),
        (make_pdf(["a"])[:200], "PDF_DAMAGED"),
    ],
)
def test_unusable_pdfs_fail_with_a_clear_code(data: bytes, code: str) -> None:
    with pytest.raises(IngestionError) as caught:
        extract_pages(data, PDF, max_pages=2)
    assert caught.value.code == code


def test_text_files_have_no_page_numbers() -> None:
    assert extract_pages(b"hello", TEXT, max_pages=1) == [Page(None, "hello")]
    with pytest.raises(IngestionError, match="NO_TEXT_FOUND"):
        extract_pages(b" \n ", TEXT, max_pages=1)


def test_the_pdf_process_receives_no_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, dict[str, str]] = {}

    def run(*_: object, env: dict[str, str], **__: object) -> subprocess.CompletedProcess[bytes]:
        seen["env"] = env
        return subprocess.CompletedProcess([], 0, stdout=b'{"pages": ["text"]}')

    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    monkeypatch.setattr(subprocess, "run", run)
    extract_pages(b"", PDF, max_pages=1)
    assert set(seen["env"]) <= {"SYSTEMROOT"}


def test_fake_embeddings_are_repeatable_and_reflect_shared_words() -> None:
    result = FakeEmbeddings().embed(["red apple", "red pear", "blue sky", ""])
    red_apple, red_pear, blue_sky, empty = result.vectors
    assert all(len(vector) == EMBEDDING_DIMENSIONS for vector in result.vectors)
    assert FakeEmbeddings().embed(["red apple"]).vectors == [red_apple]

    def similarity(other: Sequence[float]) -> float:
        return sum(a * b for a, b in zip(red_apple, other, strict=True))

    assert similarity(red_pear) > similarity(blue_sky)
    assert sum(empty) == 1
