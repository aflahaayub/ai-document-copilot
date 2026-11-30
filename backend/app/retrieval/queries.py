"""The two searches over document_chunks: by meaning (pgvector) and by words (full-text).

Each returns the best chunks first, looking only at the chunks the filters allow.
Decided in docs/plans/step-18-search.md; walked through in notes/rag/search-step-by-step.md.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Select, Text, cast, extract, func, select, text
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import DocumentChunk, SourceDocument

# How many chunks each search hands to RRF (step 18, decision 4: Dave's value, not tuned).
CANDIDATES = 50


@dataclass(frozen=True)
class Filters:
    """Which filings to search. None (or an empty list) means no limit."""

    tickers: list[str] | None = None  # e.g. ["AAPL"]
    # The year the filing's fiscal year ends in, as each company names it (decision 2).
    fiscal_years: list[int] | None = None  # e.g. [2024]


@dataclass(frozen=True)
class Hit:
    chunk_id: UUID
    # Vector search: cosine distance, smaller = closer in meaning.
    # Keyword search: ts_rank, bigger = more of the question's words, more often.
    score: float


async def vector_search(
    session: AsyncSession,
    question_embedding: list[float],
    filters: Filters,
    limit: int = CANDIDATES,
) -> list[Hit]:
    """The chunks closest in meaning to the question, closest first."""
    distance = DocumentChunk.embedding.cosine_distance(question_embedding)
    statement = _filtered(select(DocumentChunk.id, distance), filters)
    statement = statement.order_by(distance).limit(limit)
    # When Postgres uses the HNSW index, it stops after ~40 candidates (pgvector's default
    # ef_search), so it returns 40 rows, not 50, and filters can remove even those. Measured:
    # unfiltered -> 40 rows without this setting. With a filter, Postgres skips the index and
    # compares every allowed chunk (exact), so this doesn't matter there today. An iterative
    # scan keeps searching until `limit` rows are found, in exact distance order. Lasts until
    # the transaction ends.
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    rows = await session.execute(statement)
    return [Hit(chunk_id, score) for chunk_id, score in rows]


async def keyword_search(
    session: AsyncSession,
    question: str,
    filters: Filters,
    limit: int = CANDIDATES,
) -> list[Hit]:
    """The chunks containing the most of the question's words, best first."""
    query = _any_of_the_words(question)
    rank = func.ts_rank(DocumentChunk.search_vector, query)
    statement = _filtered(select(DocumentChunk.id, rank), filters)
    statement = (
        statement.where(DocumentChunk.search_vector.op("@@")(query))
        # ts_rank often ties (step 17: five chunks at 1.000); the id keeps the order stable.
        .order_by(rank.desc(), DocumentChunk.id)
        .limit(limit)
    )
    rows = await session.execute(statement)
    return [Hit(chunk_id, score) for chunk_id, score in rows]


def _any_of_the_words(question: str):
    """Postgres' own normalized words for the question, joined with OR instead of AND.

    plainto_tsquery("How did AWS sales change?") is 'aw' & 'sale' & 'chang': a chunk would need
    all of them. Long questions would match almost nothing (decision 3), so each & becomes |.
    """
    all_words = func.plainto_tsquery("english", question)
    return cast(func.replace(cast(all_words, Text), "&", "|"), TSQUERY)


def _filtered(statement: Select, filters: Filters) -> Select:
    """Only chunks from the filings the filters allow (applied before ranking, not after)."""
    statement = statement.join(
        SourceDocument, SourceDocument.id == DocumentChunk.document_id
    )
    if filters.tickers:
        statement = statement.where(SourceDocument.ticker.in_(filters.tickers))
    if filters.fiscal_years:
        statement = statement.where(
            extract("year", SourceDocument.report_date).in_(filters.fiscal_years)
        )
    return statement
