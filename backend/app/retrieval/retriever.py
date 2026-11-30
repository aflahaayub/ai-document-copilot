"""Question -> the passages most likely to answer it, ready to cite.

The whole search (stage 4 in README.md): embed, both searches, RRF, then load the top chunks
with their filing's details. Decided in docs/plans/step-18-search.md.
"""

from dataclasses import dataclass
from uuid import UUID

from openai import AsyncOpenAI
from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.companies import COMPANY_NAMES
from app.database.models import DocumentChunk, SourceDocument
from app.retrieval.embeddings import embed_question
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.queries import Filters, Hit, keyword_search, vector_search

# How many passages search returns (step 18, decision 4: 8 × ≤ 800 tokens ≤ 6,400 tokens).
RESULTS = 8


@dataclass(frozen=True)
class Passage:
    """One chunk, with everything a citation needs, and how search found it."""

    chunk_id: UUID
    ticker: str
    company: str
    fiscal_year: int  # the year the filing's fiscal year ends in
    form_type: str
    section: str | None  # None for text before Item 1
    # Printed page numbers. Ingestion always sets them; the columns allow NULL.
    page_start: int | None
    page_end: int | None
    source_url: str
    content: str  # the chunk's header line + text
    vector_rank: int | None  # 1 = closest in meaning; None = not in the vector list
    keyword_rank: int | None  # 1 = best word match; None = not in the keyword list
    rrf_score: float


async def search(
    session: AsyncSession,
    openai: AsyncOpenAI,
    question: str,
    filters: Filters | None = None,  # None: all companies, all years
    limit: int = RESULTS,
) -> list[Passage]:
    filters = filters or Filters()
    embedding = await embed_question(openai, question)
    vector_hits = await vector_search(session, embedding, filters)
    keyword_hits = await keyword_search(session, question, filters)
    return await fuse_and_load(session, vector_hits, keyword_hits, limit)


async def fuse_and_load(
    session: AsyncSession,
    vector_hits: list[Hit],
    keyword_hits: list[Hit],
    limit: int = RESULTS,
) -> list[Passage]:
    """RRF over the two lists, then the top `limit` chunks as passages, best first.

    Separate from `search` so evals can score one list alone (pass [] for the other):
    RRF over a single list keeps its order.
    """
    vector_ids = [hit.chunk_id for hit in vector_hits]
    keyword_ids = [hit.chunk_id for hit in keyword_hits]
    fused = reciprocal_rank_fusion(vector_ids, keyword_ids)[:limit]
    rows = await _load(session, [chunk_id for chunk_id, _ in fused])
    vector_rank = {chunk_id: rank for rank, chunk_id in enumerate(vector_ids, 1)}
    keyword_rank = {chunk_id: rank for rank, chunk_id in enumerate(keyword_ids, 1)}

    passages = []
    for chunk_id, score in fused:
        row = rows[chunk_id]
        passages.append(
            Passage(
                chunk_id=chunk_id,
                ticker=row.ticker,
                company=COMPANY_NAMES[row.ticker],
                fiscal_year=row.report_date.year,
                form_type=row.form_type,
                section=row.section,
                page_start=row.page_start,
                page_end=row.page_end,
                source_url=row.source_url,
                content=row.content,
                vector_rank=vector_rank.get(chunk_id),
                keyword_rank=keyword_rank.get(chunk_id),
                rrf_score=score,
            )
        )
    return passages


async def _load(session: AsyncSession, chunk_ids: list[UUID]) -> dict[UUID, Row]:
    """The chunks and their filings, in one query (the order is restored by the caller).

    Only the columns a passage needs: loading whole rows would also fetch each chunk's
    1,536-number embedding and the filing's full Markdown (measured: ~210 ms for 8 chunks).
    """
    statement = (
        select(
            DocumentChunk.id,
            DocumentChunk.section,
            DocumentChunk.page_start,
            DocumentChunk.page_end,
            DocumentChunk.content,
            SourceDocument.ticker,
            SourceDocument.report_date,
            SourceDocument.form_type,
            SourceDocument.source_url,
        )
        .join(SourceDocument, SourceDocument.id == DocumentChunk.document_id)
        .where(DocumentChunk.id.in_(chunk_ids))
    )
    rows = await session.execute(statement)
    return {row.id: row for row in rows}
