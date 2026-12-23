from uuid import UUID

from app.modules.retrieval.search import fuse

A, B, C, D = (UUID(int=number) for number in range(4))


def test_items_in_both_rankings_come_first() -> None:
    assert fuse([A, B, C], [D, C]) == [C, A, D, B]


def test_ties_have_a_stable_order() -> None:
    assert fuse([B], [A]) == [A, B]
    assert fuse([], []) == []
