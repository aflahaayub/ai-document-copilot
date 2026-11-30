"""The two searches, against the real database (read-only). No OpenAI calls: a chunk's own stored
embedding stands in for a question's."""

import asyncio
from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy import extract, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DocumentChunk, SourceDocument
from app.database.session import create_db_engine
from app.retrieval.queries import (
    CANDIDATES,
    Filters,
    Hit,
    keyword_search,
    vector_search,
)

pytestmark = pytest.mark.integration


def run[T](work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Run `work` with a database session, rolled back afterwards (nothing is written)."""

    async def main() -> T:
        engine = create_db_engine()
        try:
            async with AsyncSession(engine) as session:
                return await work(session)
        finally:
            await engine.dispose()

    # psycopg can't run async on Windows' default event loop (see backend/README.md).
    return asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)


async def a_chunk(session: AsyncSession, ticker: str, year: int) -> DocumentChunk:
    """Some chunk from that filing (the 10th, so not a front-matter one)."""
    statement = (
        select(DocumentChunk)
        .join(SourceDocument, SourceDocument.id == DocumentChunk.document_id)
        .where(SourceDocument.ticker == ticker)
        .where(extract("year", SourceDocument.report_date) == year)
        .where(DocumentChunk.chunk_index == 10)
    )
    return (await session.execute(statement)).scalar_one()


async def filings_of(session: AsyncSession, hits: list[Hit]) -> set[tuple[str, int]]:
    """The (ticker, fiscal year) of every hit."""
    statement = (
        select(SourceDocument.ticker, extract("year", SourceDocument.report_date))
        .join(DocumentChunk, DocumentChunk.document_id == SourceDocument.id)
        .where(DocumentChunk.id.in_([hit.chunk_id for hit in hits]))
    )
    return {(ticker, int(year)) for ticker, year in await session.execute(statement)}


def test_vector_search_finds_the_chunk_itself_first():
    # Also guards the iterative scan: without it, this unfiltered search returns 40 (measured).
    async def work(session):
        chunk = await a_chunk(session, "AAPL", 2024)
        hits = await vector_search(session, list(chunk.embedding), Filters())
        return chunk, hits

    chunk, hits = run(work)
    assert hits[0].chunk_id == chunk.id
    assert hits[0].score == pytest.approx(0, abs=1e-6)  # distance to itself
    assert len(hits) == CANDIDATES
    assert [hit.score for hit in hits] == sorted(hit.score for hit in hits)


def test_filtered_vector_search_still_returns_its_full_list():
    # An Apple chunk as the "question", but only NVIDIA FY2021 allowed: the nearest chunks
    # overall are Apple's. Today Postgres searches filtered queries exactly (no index); this
    # guards against an index scan that filters too late (step 18, decision 5).
    async def work(session):
        chunk = await a_chunk(session, "AAPL", 2024)
        filters = Filters(tickers=["NVDA"], fiscal_years=[2021])
        hits = await vector_search(session, list(chunk.embedding), filters)
        return hits, await filings_of(session, hits)

    hits, filings = run(work)
    assert len(hits) == CANDIDATES
    assert filings == {("NVDA", 2021)}


def test_keyword_search_respects_filters_and_ranks_the_named_thing_first():
    async def work(session):
        filters = Filters(tickers=["MSFT"], fiscal_years=[2024])
        hits = await keyword_search(session, "Activision Blizzard acquisition", filters)
        top = await session.get(DocumentChunk, hits[0].chunk_id)
        return hits, await filings_of(session, hits), top

    hits, filings, top = run(work)
    assert filings == {("MSFT", 2024)}
    assert "Activision" in top.content
    assert [hit.score for hit in hits] == sorted(
        (hit.score for hit in hits), reverse=True
    )


def test_keyword_search_matches_any_word_of_a_long_question():
    # With AND, a chunk would need all 8 words (step 18, decision 3).
    question = "How did Amazon Web Services sales change compared to the prior year?"

    async def work(session):
        return await keyword_search(
            session, question, Filters(tickers=["AMZN"], fiscal_years=[2023])
        )

    assert len(run(work)) == CANDIDATES


def test_keyword_search_with_only_common_words_finds_nothing():
    async def work(session):
        return await keyword_search(session, "how did the", Filters())

    assert run(work) == []
