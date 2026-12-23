"""Private file storage, independent of where the files are kept."""

from typing import BinaryIO, Protocol


class FileStorage(Protocol):
    def save(self, key: str, source: BinaryIO) -> None:
        """Store a file completely or not at all."""
        ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None:
        """Remove a file. Succeeds if it is already gone."""
        ...
