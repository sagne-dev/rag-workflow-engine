import hashlib
from io import BytesIO

import pytest

from app.core.errors import AppError
from app.modules.documents.exceptions import (
    EmptyFileError,
    FileTooLargeError,
    UnsupportedFileError,
)
from app.modules.documents.file_check import CheckedFile, check_file


def _check(name: str | None, content: bytes, max_bytes: int = 1000) -> CheckedFile:
    return check_file(name, BytesIO(content), max_bytes=max_bytes)


def test_accepts_pdf_and_text() -> None:
    assert _check("Report.PDF", b"%PDF-1.7 ...").media_type == "application/pdf"
    checked = _check("notes.md", "naïve".encode())
    assert (checked.media_type, checked.size_bytes) == ("text/plain", 6)
    assert checked.sha256 == hashlib.sha256("naïve".encode()).hexdigest()


def test_leaves_the_file_at_its_start() -> None:
    file = BytesIO(b"hello")
    check_file("a.txt", file, max_bytes=5)
    assert file.read() == b"hello"


@pytest.mark.parametrize(
    ("name", "content", "error"),
    [
        ("a.pdf", b"MZ not a pdf", UnsupportedFileError),
        ("a.txt", b"PK\x03\x04\x00\x00", UnsupportedFileError),
        ("a.txt", b"\xff\xfeh\x00i\x00", UnsupportedFileError),
        ("a.txt", b"cut off \xe2\x82", UnsupportedFileError),
        ("a.exe", b"hello", UnsupportedFileError),
        ("pdf", b"%PDF-", UnsupportedFileError),
        (None, b"hello", UnsupportedFileError),
        ("a.txt", b"", EmptyFileError),
        ("a.pdf", b"", EmptyFileError),
        ("a.txt", b"x" * 1001, FileTooLargeError),
    ],
)
def test_refuses(name: str | None, content: bytes, error: type[AppError]) -> None:
    with pytest.raises(error):
        _check(name, content)


@pytest.mark.parametrize(
    ("name", "cleaned"),
    [
        ("../../etc/passwd.txt", "passwd.txt"),
        ("C:\\Users\\me\\plan.txt", "plan.txt"),
        ("in\r\nvoice\0.txt", "invoice.txt"),
        ("safe\u202etxt.exe.txt", "safetxt.exe.txt"),
        ("x" * 500 + ".txt", "x" * 196 + ".txt"),
    ],
)
def test_cleans_names(name: str, cleaned: str) -> None:
    assert _check(name, b"hello").filename == cleaned
