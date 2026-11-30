"""Fusing and loading, against the real database (read-only, no OpenAI: a chunk's own
embedding stands in for the question's)."""

import pytest

from app.retrieval.queries import Filters, keyword_search, vector_search
from app.retrieval.retriever import RESULTS, fuse_and_load
from tests.retrieval.test_queries import a_chunk, run

pytestmark = pytest.mark.integration

FILTERS = Filters(tickers=["AMZN"], fiscal_years=[2023])


def test_passages_are_ready_to_cite():
    async def work(session):
        chunk = await a_chunk(session, "AMZN", 2023)
        vector_hits = await vector_search(session, list(chunk.embedding), FILTERS)
        keyword_hits = await keyword_search(session, "AWS sales", FILTERS)
        return await fuse_and_load(session, vector_hits, keyword_hits)

    passages = run(work)
    assert len(passages) == RESULTS
    for p in passages:
        assert (p.ticker, p.company, p.fiscal_year, p.form_type) == (
            "AMZN",
            "Amazon.com, Inc.",
            2023,
            "10-K",
        )
        assert p.page_start is not None and p.page_start <= p.page_end
        assert p.source_url.startswith("https://www.sec.gov/")
        assert p.content.startswith("Amazon.com, Inc. (AMZN) · Form 10-K")
        assert p.vector_rank or p.keyword_rank  # found by at least one search
    scores = [p.rrf_score for p in passages]
    assert scores == sorted(scores, reverse=True)


def test_one_list_alone_keeps_its_order():
    # What step 22 uses to score "vector only".
    async def work(session):
        chunk = await a_chunk(session, "AMZN", 2023)
        vector_hits = await vector_search(session, list(chunk.embedding), FILTERS)
        return vector_hits, await fuse_and_load(session, vector_hits, [])

    vector_hits, passages = run(work)
    assert [p.chunk_id for p in passages] == [h.chunk_id for h in vector_hits[:RESULTS]]
    assert [p.vector_rank for p in passages] == list(range(1, RESULTS + 1))
    assert all(p.keyword_rank is None for p in passages)
