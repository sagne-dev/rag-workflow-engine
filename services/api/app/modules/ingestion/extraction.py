"""Turns a stored file into pages of clean text."""

import json
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from app.modules.documents.file_check import PDF
from app.modules.ingestion.exceptions import IngestionError

_PDF_SCRIPT = Path(__file__).with_name("extract_pdf.py")
_PDF_TIMEOUT_SECONDS = 90
MAX_CHARS = 5_000_000

# Control characters except tab and newline, lone surrogates (which PostgreSQL
# rejects), soft hyphens, zero-width spaces and byte order marks.
_UNWANTED = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff\u00ad\u200b\ufeff]")


@dataclass(frozen=True, slots=True)
class Page:
    number: int | None  # Plain text has no pages.
    text: str


def extract_pages(data: bytes, media_type: str, *, max_pages: int) -> list[Page]:
    if media_type == PDF:
        texts = _extract_pdf(data, max_pages)
        pages = [Page(number, clean_text(text)) for number, text in enumerate(texts, start=1)]
    else:
        text = data.decode("utf-8")
        if len(text) > MAX_CHARS:
            raise IngestionError("TEXT_TOO_LONG")
        pages = [Page(None, clean_text(text))]
    if not any(page.text for page in pages):
        raise IngestionError("NO_TEXT_FOUND")
    return pages


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\r\n?|\f", "\n", text)
    text = _UNWANTED.sub("", text)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _extract_pdf(data: bytes, max_pages: int) -> list[str]:
    # Windows cannot start Python without SYSTEMROOT. Nothing else is passed on.
    environment = {key: os.environ[key] for key in ("SYSTEMROOT",) if key in os.environ}
    try:
        process = subprocess.run(  # noqa: S603  # fixed program and numeric arguments
            [sys.executable, "-I", str(_PDF_SCRIPT), str(max_pages), str(MAX_CHARS)],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # Parser warnings can quote the document.
            timeout=_PDF_TIMEOUT_SECONDS,
            env=environment,
            check=True,
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise IngestionError("PDF_TOO_COMPLEX") from None
    result = json.loads(process.stdout)
    if "error" in result:
        raise IngestionError(result["error"])
    pages: list[str] = result["pages"]
    return pages
