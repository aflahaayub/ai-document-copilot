"""Ingest the filings listed in data/downloads/manifest.json.

From backend/:
    uv run --group ingest python -m ingest.run              # all 25 filings (≈ $0.04)
    uv run --group ingest python -m ingest.run --only AAPL  # one company
    uv run --group ingest python -m ingest.run --dry-run    # convert + chunk; no OpenAI, no writes
    uv run --group ingest python -m ingest.run --preview    # also write chunks to data/preview/
"""

import argparse
import statistics

import tiktoken
from openai import OpenAI

from app.config import settings
from app.database.models import EMBEDDING_DIMENSIONS
from ingest.chunks import Chunk, chunk_document, filing_label
from ingest.document import build_document
from ingest.embed import embed_texts
from ingest.manifest import DOWNLOADS_DIR, Filing, read_manifest
from ingest.store import create_sync_engine, save_filing

PREVIEW_DIR = DOWNLOADS_DIR.parent / "preview"
# The tokenizer OpenAI names for text-embedding-3-small. Downloaded once, then cached.
ENCODING = "cl100k_base"
# text-embedding-3-small, from OpenAI's pricing page (checked 2026-11-30).
DOLLARS_PER_MILLION_TOKENS = 0.02
# The SDK retries 408/409/429/5xx with growing waits; its default is 2. Raised so a
# per-minute rate limit has time to reset instead of failing the run (5 is chosen, step 16).
MAX_RETRIES = 5


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--only", metavar="TICKER", help="ingest only this company, e.g. AAPL"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="convert and chunk, but call no API and write nothing",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help=f"write each filing's chunks to {PREVIEW_DIR} for reading",
    )
    args = parser.parse_args()

    if settings.openai_embedding_dimensions != EMBEDDING_DIMENSIONS:
        raise SystemExit(
            f"OPENAI_EMBEDDING_DIMENSIONS is {settings.openai_embedding_dimensions}, but the "
            f"document_chunks.embedding column holds {EMBEDDING_DIMENSIONS} numbers."
        )
    filings = [
        f for f in read_manifest() if not args.only or f.ticker == args.only.upper()
    ]
    engine = None if args.dry_run else create_sync_engine()
    client = (
        None
        if args.dry_run
        else OpenAI(
            api_key=settings.openai_api_key.get_secret_value(), max_retries=MAX_RETRIES
        )
    )
    if client is not None:
        print(
            f"Embedding model: {settings.openai_embedding_model} ({EMBEDDING_DIMENSIONS} numbers)"
        )
    encoding = tiktoken.get_encoding(ENCODING)

    def count_tokens(text: str) -> int:
        return len(encoding.encode_ordinary(text))

    total_chunks = total_tokens = total_embedded = 0
    for filing in filings:
        document = build_document(filing.path.read_text(encoding="utf-8"))
        chunks = chunk_document(document, filing_label(filing), count_tokens)
        if args.preview:
            write_preview(filing, chunks)

        sizes = [chunk.token_count for chunk in chunks]
        total_chunks += len(chunks)
        total_tokens += sum(sizes)
        status = "(dry run)"
        if client is not None and engine is not None:
            # Embed first (network), then write in one short transaction (step 16, decision 1).
            embeddings = embed_texts(
                client,
                [chunk.content for chunk in chunks],
                model=settings.openai_embedding_model,
                dimensions=EMBEDDING_DIMENSIONS,
            )
            save_filing(engine, filing, document.markdown, chunks, embeddings.vectors)
            total_embedded += embeddings.tokens
            status = f"saved, OpenAI counted {embeddings.tokens:,} tokens"

        print(
            f"{filing.ticker:5} FY ending {filing.report_date}  chunks={len(chunks):4}  "
            f"tokens={sum(sizes):7,} (min/median/max {min(sizes)}/"
            f"{statistics.median(sizes):.0f}/{max(sizes)})  {status}",
            flush=True,
        )

    print(
        f"Done: {len(filings)} filing(s), {total_chunks:,} chunks, {total_tokens:,} tokens."
    )
    if client is not None:
        cost = total_embedded / 1_000_000 * DOLLARS_PER_MILLION_TOKENS
        print(f"OpenAI counted {total_embedded:,} tokens, about ${cost:.4f}.")


def write_preview(filing: Filing, chunks: list[Chunk]) -> None:
    PREVIEW_DIR.mkdir(exist_ok=True)
    parts = [
        f"<!-- chunk {c.index} · {c.token_count} tokens -->\n\n{c.content}"
        for c in chunks
    ]
    path = PREVIEW_DIR / f"{filing.ticker}-{filing.report_date}.md"
    path.write_text("\n\n---\n\n".join(parts) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
