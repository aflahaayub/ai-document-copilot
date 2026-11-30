"""Database writes for ingestion. Plain (sync) SQLAlchemy: this is a one-off script, not a
request handler, so async would add complexity for nothing. Same URL as the app and Alembic."""

from uuid import UUID

from sqlalchemy import Engine, create_engine, delete
from sqlalchemy.dialects.postgresql import insert

from app.database.models import DocumentChunk, SourceDocument
from app.database.session import database_url
from ingest.chunks import Chunk
from ingest.manifest import Filing


def create_sync_engine() -> Engine:
    return create_engine(database_url())


def save_filing(
    engine: Engine,
    filing: Filing,
    markdown: str,
    chunks: list[Chunk],
    embeddings: list[list[float]],
) -> UUID:
    """Replace everything stored for this filing, in one transaction.

    1. Insert the filing's row, or update it if this filing was ingested before. Matched by
       accession_number (SEC's unique filing id, a unique column), so re-running never
       creates a second row. Returns its id, which the chunks need.
    2. Delete its old chunks.
    3. Insert the new chunks.

    If anything fails, Postgres rolls back all three: the filing keeps its previous state.
    """
    values = {
        "ticker": filing.ticker,
        "cik": filing.cik,
        "form_type": filing.form_type,
        "accession_number": filing.accession_number,
        "filing_date": filing.filing_date,
        "report_date": filing.report_date,
        "source_url": filing.source_url,
        "content": markdown,
    }
    upsert = (
        insert(SourceDocument)
        .values(**values)
        .on_conflict_do_update(
            index_elements=[SourceDocument.accession_number], set_=values
        )
        .returning(SourceDocument.id)
    )
    rows = [
        {
            "chunk_index": chunk.index,
            "content": chunk.content,
            "section": chunk.section,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "token_count": chunk.token_count,
            "embedding": embedding,
        }
        for chunk, embedding in zip(chunks, embeddings, strict=True)
    ]
    with engine.begin() as connection:
        document_id = connection.execute(upsert).scalar_one()
        connection.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        connection.execute(
            insert(DocumentChunk), [{**row, "document_id": document_id} for row in rows]
        )
    return document_id
