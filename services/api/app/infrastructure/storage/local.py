"""Keeps files in a private directory that no web server exposes."""

import os
import re
import shutil
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

_UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_KEY = re.compile(rf"{_UUID}/{_UUID}")


class LocalFileStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def save(self, key: str, source: BinaryIO) -> None:
        target = self._path(key)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        partial = target.with_name(f"{target.name}.{uuid4().hex}.part")
        try:
            with partial.open("xb") as file:
                shutil.copyfileobj(source, file)
                file.flush()
                os.fsync(file.fileno())
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def _path(self, key: str) -> Path:
        # Two IDs and nothing else, so a key can never leave the root directory.
        if not _KEY.fullmatch(key):
            raise ValueError("Invalid storage key")
        return self._root / key
