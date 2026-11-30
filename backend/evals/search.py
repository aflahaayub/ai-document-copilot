"""Try search with one question and see what it returns. From backend/:

    uv run python -m evals.search "How did AWS sales change compared to the prior year?" --ticker AMZN --year 2023

Calls the same `search` the agent will use. Costs one OpenAI embedding (~10-30 tokens).
"""

import argparse
import asyncio
import sys

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import create_db_engine
from app.retrieval.embeddings import create_openai_client
from app.retrieval.queries import Filters
from app.retrieval.retriever import RESULTS, search


async def main(question: str, filters: Filters, limit: int) -> None:
    engine, openai = create_db_engine(), create_openai_client()
    try:
        async with AsyncSession(engine) as session:
            passages = await search(session, openai, question, filters, limit)
    finally:
        await engine.dispose()
        await openai.close()

    for number, p in enumerate(passages, start=1):
        pages = (
            f"p. {p.page_start}"
            if p.page_start == p.page_end
            else f"pp. {p.page_start}-{p.page_end}"
        )
        text = p.content.split("\n\n", 1)[-1].replace("\n", " ")
        print(
            f"{number}. {p.ticker} FY{p.fiscal_year} · {p.section or '(before Item 1)'} · {pages}\n"
            f"   vector rank {p.vector_rank or '-'}, keyword rank {p.keyword_rank or '-'}, "
            f"RRF {p.rrf_score:.5f}\n"
            f"   {text[:160]}…\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Try search with one question.")
    parser.add_argument("question")
    parser.add_argument("--ticker", action="append", help="repeatable, e.g. AMZN")
    parser.add_argument(
        "--year", type=int, action="append", help="fiscal year, repeatable"
    )
    parser.add_argument("--limit", type=int, default=RESULTS)
    args = parser.parse_args()
    # The filings use characters ("·", "’", "–") that Windows' default console encoding can't print.
    sys.stdout.reconfigure(encoding="utf-8")
    filters = Filters(tickers=args.ticker, fiscal_years=args.year)
    # psycopg can't run async on Windows' default event loop (see backend/README.md).
    asyncio.run(
        main(args.question, filters, args.limit), loop_factory=asyncio.SelectorEventLoop
    )
