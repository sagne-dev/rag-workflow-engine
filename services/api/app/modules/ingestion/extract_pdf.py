"""Extracts text from a PDF. Runs as a separate, limited process, not as an import.

Reads the PDF from stdin and writes JSON to stdout: either `{"pages": [...]}` or
`{"error": "CODE"}`. It gets no environment variables, so it holds no secrets.
"""

import io
import json
import sys

from pypdf import PdfReader

_MEMORY_BYTES = 1024**3
_CPU_SECONDS = 60


def _limit_resources() -> None:
    if sys.platform != "win32":  # The worker container is Linux.
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (_MEMORY_BYTES, _MEMORY_BYTES))
        resource.setrlimit(resource.RLIMIT_CPU, (_CPU_SECONDS, _CPU_SECONDS))


def _extract(data: bytes, max_pages: int, max_chars: int) -> dict[str, object]:
    reader = PdfReader(io.BytesIO(data))
    # Many files are encrypted with an empty password and open normally.
    if reader.is_encrypted and not reader.decrypt(""):
        return {"error": "PDF_ENCRYPTED"}
    if len(reader.pages) > max_pages:
        return {"error": "TOO_MANY_PAGES"}
    pages: list[str] = []
    remaining = max_chars
    for page in reader.pages:
        text = page.extract_text()
        remaining -= len(text)
        if remaining < 0:
            return {"error": "TEXT_TOO_LONG"}
        pages.append(text)
    return {"pages": pages}


def main() -> None:
    _limit_resources()
    max_pages, max_chars = map(int, sys.argv[1:3])
    try:
        result = _extract(sys.stdin.buffer.read(), max_pages, max_chars)
    except (MemoryError, RecursionError):
        result = {"error": "PDF_TOO_COMPLEX"}
    except Exception:  # A damaged file can fail anywhere inside the parser.
        result = {"error": "PDF_DAMAGED"}
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
