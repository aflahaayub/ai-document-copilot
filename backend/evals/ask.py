"""Ask the assistant one question from the terminal: no UI, nothing saved. From backend/:

    uv run python -m evals.ask "How did AWS sales change in 2023?"

Prints the answer as it streams, then each search the agent ran (with its filters), the
citations, and what the question cost. Uses the same agent and search as the app.
"""

import argparse
import asyncio
import sys
import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.agent import AnswerDone, answer_stream, chat_model
from app.assistant.deps import deps_for
from app.config import settings
from app.database.session import create_db_engine
from app.retrieval.embeddings import create_openai_client
from evals.prices import cost


async def main(question: str) -> None:
    engine, openai = create_db_engine(), create_openai_client()
    started = time.perf_counter()
    first_text = None
    done = None
    try:
        async with AsyncSession(engine) as session:
            deps = deps_for(session, openai)
            print(f"Q: {question}\nA: ", end="", flush=True)
            async for item in answer_stream(chat_model(openai), deps, question):
                if isinstance(item, AnswerDone):
                    done = item
                else:
                    first_text = first_text or time.perf_counter()
                    print(item, end="", flush=True)
    finally:
        await engine.dispose()
        await openai.close()
    total = time.perf_counter() - started
    assert done is not None

    print("\n\nSearches:")
    for number, s in enumerate(deps.searches, start=1):
        print(
            f"  {number}. {s.query!r}  companies={s.filters.tickers}  "
            f"years={s.filters.fiscal_years}  -> {', '.join(s.labels) or 'nothing'}"
        )

    answer = done.answer
    print("\nCitations:")
    for c in answer.citations:
        pages = (
            f"p. {c.page_start}"
            if c.page_start == c.page_end
            else f"pp. {c.page_start}-{c.page_end}"
        )
        print(f"  [{c.label}] {c.ticker} FY{c.fiscal_year} · {c.section} · {pages}")
    if not answer.citations:
        print("  (none)")
    if answer.unknown_labels:
        print(f"  !! markers that match no retrieved passage: {answer.unknown_labels}")
    flags = [
        name
        for name, on in (
            ("not enough evidence", answer.insufficient_evidence),
            ("declined investment advice", answer.declined_advice),
            ("wrote text before searching", done.text_before_search),
        )
        if on
    ]
    if flags:
        print(f"  Flags: {', '.join(flags)}")

    u = done.usage
    dollars = cost(settings.openai_chat_model, u)
    print(
        f"\nModel: {settings.openai_chat_model} · {u.requests} model calls · "
        f"{u.input_tokens:,} input tokens ({u.cache_read_tokens:,} cached) · "
        f"{u.output_tokens:,} output tokens ({u.output_reasoning_tokens:,} reasoning)\n"
        f"Cost ≈ ${dollars:.4f} (plus ≈ $0.000002 per search for embedding the query) · "
        f"first words after {first_text - started:.1f} s · done after {total:.1f} s"
        if first_text
        else f"done after {total:.1f} s"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask the assistant one question.")
    parser.add_argument("question")
    args = parser.parse_args()
    # The answers use characters ("·", "’", "–") that Windows' default console can't print.
    sys.stdout.reconfigure(encoding="utf-8")
    # psycopg can't run async on Windows' default event loop (see backend/README.md).
    asyncio.run(main(args.question), loop_factory=asyncio.SelectorEventLoop)
