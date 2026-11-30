"""Reciprocal Rank Fusion (RRF): merge ranked lists using positions only, never scores.

Explained with a worked example in notes/rag/hybrid-retrieval-and-rrf.md.
"""

from collections.abc import Hashable, Sequence

# The constant from the paper that introduced RRF (Cormack, Clarke and Büttcher, 2009);
# not tuned for our data (step 18, decision 4).
RRF_K = 60


def reciprocal_rank_fusion[T: Hashable](
    *rankings: Sequence[T], k: int = RRF_K
) -> list[tuple[T, float]]:
    """Each item scores 1 / (k + rank) in every list it appears in (rank 1 = first); the
    scores are added. Returns (item, score) pairs, highest score first.

    Items with equal scores keep the order in which they first appear (the first list
    first), so the result is the same on every run.
    """
    scores: dict[T, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (k + rank)
    # sorted() is stable: ties stay in first-appearance order.
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
