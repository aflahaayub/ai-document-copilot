"""Check the assistant's answers (step 26). From backend/:

    uv run python -m evals.answer_eval                      # the model in OPENAI_CHAT_MODEL
    uv run python -m evals.answer_eval --model gpt-6.2-sol  # compare another model
    uv run python -m evals.answer_eval --show               # also print every answer

Runs the real agent (real model, real search) on evals/search_questions.json:
- the 20 test questions: does the answer cite a passage whose pages include an expected page,
  and does it state the key facts (`must_mention`)?
- the questions the filings can't answer (`decline_questions`): does it start with the fixed
  sentence (cited related facts may follow)?
Also measures cost, time to the first word, and where that time goes. Nothing is saved.
Costs ≈ $0.03 on gpt-6-luna (calculated: 25 questions × ≈ $0.001).
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.assistant.agent import AnswerDone, answer_stream, chat_model
from app.assistant.deps import deps_for
from app.config import settings
from app.database.session import create_db_engine
from app.retrieval.embeddings import create_openai_client
from evals.prices import cost

QUESTIONS = Path(__file__).with_name("search_questions.json")


@dataclass
class Run:
    """One question through the agent, with timings in seconds from the start."""

    question: dict
    done: AnswerDone
    searches: list = field(default_factory=list)
    search_times: list[tuple[float, float]] = field(default_factory=list)
    first_word: float | None = None
    total: float = 0.0


async def ask(engine: AsyncEngine, openai, model_name: str, question: dict) -> Run:
    started = time.perf_counter()
    async with AsyncSession(engine) as session:
        deps = deps_for(session, openai)
        search_times: list[tuple[float, float]] = []
        real_search = deps.search

        async def timed_search(query, filters):
            begin = time.perf_counter() - started
            passages = await real_search(query, filters)
            search_times.append((begin, time.perf_counter() - started))
            return passages

        deps.search = timed_search
        first_word, done = None, None
        async for item in answer_stream(
            chat_model(openai, model_name), deps, question["question"]
        ):
            if isinstance(item, AnswerDone):
                done = item
            elif first_word is None:
                first_word = time.perf_counter() - started
    assert done is not None
    return Run(
        question,
        done,
        deps.searches,
        search_times,
        first_word,
        time.perf_counter() - started,
    )


def cites_expected_page(run: Run) -> bool:
    q = run.question
    expected = set(q["expected_pages"])
    return any(
        c.ticker in q["tickers"]
        and c.fiscal_year in q["fiscal_years"]
        and expected & set(range(c.page_start or 0, (c.page_end or 0) + 1))
        for c in run.done.answer.citations
    )


def missing_facts(run: Run) -> list[str]:
    text = run.done.answer.answer.lower()
    return [
        " / ".join(options)
        for options in run.question["must_mention"]
        if not any(option.lower() in text for option in options)
    ]


def used_the_right_filters(run: Run) -> bool:
    """Did at least one search use exactly the question's company and year?"""
    q = run.question
    return any(
        s.filters.tickers == q["tickers"]
        and s.filters.fiscal_years == q["fiscal_years"]
        for s in run.searches
    )


def declined_properly(run: Run) -> bool:
    """Starts with the fixed sentence it should. After it, cited related facts are allowed
    (instructions.md, rule 4, changed in step 26)."""
    answer = run.done.answer
    expect = run.question["expect"]
    if expect == "declined advice":
        return answer.declined_advice
    if expect == "not enough evidence":
        return answer.insufficient_evidence
    return answer.insufficient_evidence or answer.declined_advice


def uncited(run: Run) -> bool:
    """An answer with no citations that doesn't start with a fixed sentence: any figure in
    it is unsupported. (What Milestone 7's validator will reject.)"""
    answer = run.done.answer
    return not answer.citations and not (
        answer.insufficient_evidence or answer.declined_advice
    )


def mark(ok: bool) -> str:
    return "yes" if ok else "NO"


async def main(model_name: str, show: bool) -> None:
    data = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    engine, openai = create_db_engine(), create_openai_client()
    try:
        answers = [await ask(engine, openai, model_name, q) for q in data["questions"]]
        declines = [
            await ask(engine, openai, model_name, q) for q in data["decline_questions"]
        ]
    finally:
        await engine.dispose()
        await openai.close()
    runs = answers + declines

    print(f"Model: {model_name}\n")
    print(
        f"{'question':24} {'page':>5} {'facts':>6} {'filters':>8} {'srch':>5} {'1st word':>9} {'cost':>8}  notes"
    )
    for run in answers:
        missing = missing_facts(run)
        notes = []
        if missing:
            notes.append(f"missing: {', '.join(missing)}")
        if run.done.answer.unknown_labels:
            notes.append(f"unknown labels {run.done.answer.unknown_labels}")
        if run.done.text_before_search:
            notes.append("text before search")
        if run.done.answer.insufficient_evidence:
            notes.append("said not enough evidence")
        print(
            f"{run.question['id']:24} {mark(cites_expected_page(run)):>5} {mark(not missing):>6} "
            f"{mark(used_the_right_filters(run)):>8} {len(run.searches):>5} "
            f"{run.first_word or 0:>8.1f}s ${cost(model_name, run.done.usage):>7.4f}  {'; '.join(notes)}"
        )
    print()
    for run in declines:
        a = run.done.answer
        print(
            f"{run.question['id']:24} declined properly: {mark(declined_properly(run)):>3}  "
            f"citations: {len(a.citations)}  searches: {len(run.searches)}  "
            f"({run.question['why']})"
        )

    n = len(answers)
    page_ok = sum(cites_expected_page(r) for r in answers)
    facts_ok = sum(not missing_facts(r) for r in answers)
    both_ok = sum(cites_expected_page(r) and not missing_facts(r) for r in answers)
    filters_ok = sum(used_the_right_filters(r) for r in answers)
    declined_ok = sum(declined_properly(r) for r in declines)
    first_words = [r.first_word for r in runs if r.first_word is not None]
    costs = [cost(model_name, r.done.usage) for r in runs]

    print("\nSummary")
    print(f"  Cites an expected page:        {page_ok}/{n}")
    print(f"  States the key facts:          {facts_ok}/{n}")
    print(f"  Both:                          {both_ok}/{n}")
    print(f"  Searched with the right filters: {filters_ok}/{n}")
    print(f"  Declined properly:             {declined_ok}/{len(declines)}")
    print(
        f"  Answers with no citations and no fixed sentence: {sum(uncited(r) for r in runs)} of {len(runs)}"
    )
    print(
        f"  Unknown labels: {sum(len(r.done.answer.unknown_labels) for r in runs)} · "
        f"text before search: {sum(r.done.text_before_search for r in runs)} of {len(runs)} answers"
    )
    print(
        f"  Searches per question: {statistics.mean(len(r.searches) for r in runs):.1f} on average, "
        f"{max(len(r.searches) for r in runs)} at most"
    )
    print(
        f"  Time to first word: median {statistics.median(first_words):.1f} s, "
        f"max {max(first_words):.1f} s · whole answer: median "
        f"{statistics.median(r.total for r in runs):.1f} s"
    )
    print(
        f"  Cost: {sum(costs):.4f} $ for {len(runs)} questions, "
        f"{statistics.mean(costs):.5f} $ on average, {max(costs):.5f} $ at most"
    )

    # Where the wait before the first word goes, for answers with one search.
    one_search = [r for r in runs if len(r.search_times) == 1 and r.first_word]
    if one_search:
        before = statistics.median(r.search_times[0][0] for r in one_search)
        searching = statistics.median(
            r.search_times[0][1] - r.search_times[0][0] for r in one_search
        )
        after = statistics.median(
            r.first_word - r.search_times[0][1] for r in one_search
        )
        print(
            f"  Wait before the first word ({len(one_search)} answers with 1 search, medians): "
            f"model choosing the search {before:.1f} s · search {searching:.1f} s · "
            f"model reading the passages until its first word {after:.1f} s"
        )

    if show:
        for run in runs:
            print(
                f"\n--- {run.question['id']}: {run.question['question']}\n{run.done.answer.answer}"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check the assistant's answers.")
    parser.add_argument("--model", default=settings.openai_chat_model)
    parser.add_argument("--show", action="store_true", help="print every answer")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    # psycopg can't run async on Windows' default event loop (see backend/README.md).
    asyncio.run(main(args.model, args.show), loop_factory=asyncio.SelectorEventLoop)
