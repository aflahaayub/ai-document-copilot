"""Score search on the test questions (evals/search_questions.json). From backend/:

    uv run python -m evals.search_eval

For each question, three versions (vector only, keywords only, fused), with and without the
question's filters. A result is a HIT if it comes from the right filing and its page range
includes an expected page. We record the rank of the first hit; hit@k = first hit within the
top k. Uses the same functions as the app. Costs 20 OpenAI embeddings (~250 tokens).
"""

import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import create_db_engine
from app.retrieval.embeddings import create_openai_client, embed_question
from app.retrieval.queries import CANDIDATES, Filters, keyword_search, vector_search
from app.retrieval.retriever import Passage, fuse_and_load

QUESTIONS = Path(__file__).with_name("search_questions.json")
VERSIONS = ("vector", "keywords", "fused")
CUTOFFS = (1, 5, 10)


def first_hit(passages: list[Passage], question: dict) -> int | None:
    """1-based rank of the first passage that holds the answer, or None."""
    expected = set(question["expected_pages"])
    for rank, p in enumerate(passages, start=1):
        right_filing = (
            p.ticker in question["tickers"]
            and p.fiscal_year in question["fiscal_years"]
        )
        pages = set(range(p.page_start or 0, (p.page_end or 0) + 1))
        if right_filing and pages & expected:
            return rank
    return None


async def ranks_for(session, openai, question: dict, filters: Filters) -> dict:
    """First-hit rank in each version, looking at every candidate (not just the top 8)."""
    embedding = await embed_question(openai, question["question"])
    vector_hits = await vector_search(session, embedding, filters)
    keyword_hits = await keyword_search(session, question["question"], filters)
    everything = 2 * CANDIDATES  # every chunk either list holds
    lists = {
        "vector": await fuse_and_load(session, vector_hits, [], everything),
        "keywords": await fuse_and_load(session, [], keyword_hits, everything),
        "fused": await fuse_and_load(session, vector_hits, keyword_hits, everything),
    }
    return {version: first_hit(lists[version], question) for version in VERSIONS}


def summary(results: list[dict], label: str) -> None:
    n = len(results)
    print(f"\n{label} ({n} questions)")
    print(
        f"{'':10}" + "".join(f"{f'hit@{k}':>9}" for k in CUTOFFS) + f"{'in top 50':>11}"
    )
    for version in VERSIONS:
        ranks = [r[version] for r in results]
        cells = "".join(
            f"{sum(1 for x in ranks if x and x <= k):>5}/{n:<3}" for k in CUTOFFS
        )
        found = sum(1 for x in ranks if x)
        print(f"{version:10}{cells}{found:>7}/{n}")


async def main() -> None:
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    engine, openai = create_db_engine(), create_openai_client()
    filtered, unfiltered = [], []
    try:
        async with AsyncSession(engine) as session:
            for q in questions:
                filters = Filters(tickers=q["tickers"], fiscal_years=q["fiscal_years"])
                filtered.append(await ranks_for(session, openai, q, filters))
                unfiltered.append(await ranks_for(session, openai, q, Filters()))
    finally:
        await engine.dispose()
        await openai.close()

    print("First-hit rank per question (- = not found), with filters | without:")
    print(
        f"{'question':26}{'kind':17}"
        + "".join(f"{v:>9}" for v in VERSIONS)
        + "  |"
        + "".join(f"{v:>9}" for v in VERSIONS)
    )
    for q, with_f, without_f in zip(questions, filtered, unfiltered, strict=True):
        cells = "".join(f"{with_f[v] or '-':>9}" for v in VERSIONS)
        cells_u = "".join(f"{without_f[v] or '-':>9}" for v in VERSIONS)
        print(f"{q['id']:26}{q['kind']:17}{cells}  |{cells_u}")
    summary(filtered, "WITH the question's filters (how the agent will search)")
    summary(unfiltered, "WITHOUT filters (all 25 filings)")
    for kind in ("same words", "different words"):
        picked = [
            r for q, r in zip(questions, filtered, strict=True) if q["kind"] == kind
        ]
        summary(picked, f"with filters, '{kind}' questions only")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    # psycopg can't run async on Windows' default event loop (see backend/README.md).
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
