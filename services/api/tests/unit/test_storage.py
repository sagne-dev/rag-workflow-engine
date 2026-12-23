from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest

from app.infrastructure.storage.local import LocalFileStorage


@pytest.fixture
def storage(tmp_path: Path) -> LocalFileStorage:
    return LocalFileStorage(tmp_path / "root")


def test_round_trip(storage: LocalFileStorage) -> None:
    key = f"{uuid4()}/{uuid4()}"
    storage.save(key, BytesIO(b"data"))
    assert storage.read(key) == b"data"
    storage.delete(key)
    storage.delete(key)
    with pytest.raises(FileNotFoundError):
        storage.read(key)


def test_failed_save_leaves_nothing(storage: LocalFileStorage, tmp_path: Path) -> None:
    class Broken(BytesIO):
        def read(self, size: int | None = -1, /) -> bytes:
            raise OSError("connection lost")

    with pytest.raises(OSError, match="connection lost"):
        storage.save(f"{uuid4()}/{uuid4()}", Broken())
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


@pytest.mark.parametrize("key", ["../x", "/etc/passwd", "a/b", f"{uuid4()}/../{uuid4()}", ""])
def test_refuses_other_keys(storage: LocalFileStorage, key: str) -> None:
    for action in (storage.read, storage.delete):
        with pytest.raises(ValueError, match="Invalid storage key"):
            action(key)
