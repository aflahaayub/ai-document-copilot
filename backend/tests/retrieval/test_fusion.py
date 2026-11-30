"""RRF is a pure function: no database, no network."""

import pytest

from app.retrieval.fusion import reciprocal_rank_fusion


def test_the_worked_example_from_the_note():
    # notes/rag/hybrid-retrieval-and-rrf.md: vector A, B, C; keyword B, D, E.
    fused = reciprocal_rank_fusion(["A", "B", "C"], ["B", "D", "E"])
    assert [item for item, _ in fused] == ["B", "A", "D", "C", "E"]
    scores = dict(fused)
    assert scores["B"] == pytest.approx(1 / 62 + 1 / 61)  # found by both
    assert scores["A"] == pytest.approx(1 / 61)  # first in one list only


def test_found_by_both_beats_first_in_one():
    fused = reciprocal_rank_fusion(["A", "B"], ["C", "B"])
    assert fused[0][0] == "B"


def test_a_single_list_keeps_its_order():
    # How step 22 scores "vector only" and "keywords only" with the same code.
    assert [item for item, _ in reciprocal_rank_fusion(["C", "A", "B"])] == [
        "C",
        "A",
        "B",
    ]


def test_ties_keep_first_appearance_order():
    # A is 1st in list 1, B is 1st in list 2: equal scores.
    assert [item for item, _ in reciprocal_rank_fusion(["A"], ["B"])] == ["A", "B"]


def test_k_sets_the_points_per_rank():
    # k = 1: rank 1 is worth 1/(1+1) = 1/2, rank 2 is worth 1/(1+2) = 1/3.
    fused = dict(reciprocal_rank_fusion(["A", "B"], ["C", "B"], k=1))
    assert fused["A"] == pytest.approx(1 / 2)
    assert fused["B"] == pytest.approx(1 / 3 + 1 / 3)


def test_nothing_in_nothing_out():
    assert reciprocal_rank_fusion([], []) == []
