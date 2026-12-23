"""Checks an uploaded file by its content, not by what the client claims."""

import codecs
import hashlib
import unicodedata
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import BinaryIO

from app.modules.documents.exceptions import (
    EmptyFileError,
    FileTooLargeError,
    UnsupportedFileError,
)

PDF = "application/pdf"
TEXT = "text/plain"
_TYPES = {".pdf": PDF, ".txt": TEXT, ".md": TEXT}
_MAX_NAME = 200
_BLOCK = 1024 * 1024


@dataclass(frozen=True, slots=True)
class CheckedFile:
    filename: str
    media_type: str
    size_bytes: int
    sha256: str


def check_file(name: str | None, file: BinaryIO, *, max_bytes: int) -> CheckedFile:
    """Verify type and size, leaving the file positioned at its start."""
    filename, suffix = _clean_name(name or "")
    media_type = _TYPES.get(suffix)
    if media_type is None:
        raise UnsupportedFileError

    file.seek(0)
    digest = hashlib.sha256()
    decoder = codecs.getincrementaldecoder("utf-8")()
    size = 0
    try:
        while block := file.read(_BLOCK):
            if size == 0 and media_type == PDF and not block.startswith(b"%PDF-"):
                raise UnsupportedFileError
            size += len(block)
            if size > max_bytes:
                raise FileTooLargeError
            if media_type == TEXT and "\0" in decoder.decode(block):
                raise UnsupportedFileError
            digest.update(block)
        if media_type == TEXT:
            decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        raise UnsupportedFileError from None
    if size == 0:
        raise EmptyFileError
    file.seek(0)
    return CheckedFile(filename, media_type, size, digest.hexdigest())


def _clean_name(name: str) -> tuple[str, str]:
    """The name is only ever a label, but it is shown to people: keep it honest."""
    base = PurePosixPath(name.replace("\\", "/")).name
    # Category C covers control characters and the marks that reverse text direction.
    visible = "".join(
        char for char in unicodedata.normalize("NFC", base) if unicodedata.category(char)[0] != "C"
    ).strip()
    path = PurePosixPath(visible)
    suffix = path.suffix.lower()
    return path.stem[: _MAX_NAME - len(path.suffix)] + path.suffix, suffix
