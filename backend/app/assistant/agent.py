"""The agent: an LLM that searches the filings with one tool and answers with [S#] citations.

How it fits together: README.md in this folder. Decisions: docs/plans/step-23-assistant.md.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pydantic_ai
from openai import AsyncOpenAI
from pydantic_ai import Agent, RunContext, UsageLimits
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    ModelMessage,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
)
from pydantic_ai.models import Model
from pydantic_ai.models.openai import (
    OpenAIResponsesModel,
    OpenAIResponsesModelSettings,
)
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.run import AgentRunResultEvent
from pydantic_ai.usage import RunUsage

from app.assistant.deps import DocumentAgentDeps, SearchLog
from app.assistant.outputs import GroundedAnswer, build_grounded_answer
from app.config import settings
from app.retrieval.queries import Filters
from app.retrieval.retriever import Passage

# PydanticAI prints an "observability: off" banner on its first run in a terminal. We own
# our console output (and the server's logs), so it's switched off here, in code.
pydantic_ai.BANNER_ENABLED = False

# Step 23, decision 2: enough to compare a few years; caps the cost of one answer.
MAX_SEARCHES = 4
# A hard stop on model calls: one per search, one for the answer, and room for retries
# (e.g. the model passing a ticker we don't have and being asked to try again).
MAX_MODEL_CALLS = MAX_SEARCHES + 3
# Decision 1: a little thinking for choosing filters and checking passages, few extra tokens.
MODEL_SETTINGS = OpenAIResponsesModelSettings(openai_reasoning_effort="low")

# Only our 5 companies: anything else is rejected before searching, and the model retries.
Ticker = Literal["AAPL", "AMZN", "GOOGL", "MSFT", "NVDA"]

agent = Agent(
    deps_type=DocumentAgentDeps,
    output_type=str,
    instructions=Path(__file__)
    .with_name("instructions.md")
    .read_text(encoding="utf-8"),
)


@agent.tool
async def search_filings(
    ctx: RunContext[DocumentAgentDeps],
    query: str,
    companies: list[Ticker] | None = None,
    fiscal_years: list[int] | None = None,
) -> str:
    """Search the Form 10-K filings and return the most relevant passages, each with a label to cite.

    Args:
        query: What to look for, in plain words, e.g. "AWS sales growth".
        companies: Only these companies. Leave out to search all five.
        fiscal_years: Only these fiscal years (2021 to 2025), named by the year the fiscal
            year ends in. Leave out to search all years.
    """
    deps = ctx.deps
    if len(deps.searches) >= MAX_SEARCHES:
        return (
            f"Search limit reached ({MAX_SEARCHES} searches per answer). "
            "Answer from the passages you already have."
        )
    filters = Filters(tickers=list(companies or []) or None, fiscal_years=fiscal_years)
    passages = await deps.search(query, filters)
    labels = [deps.sources.add(passage) for passage in passages]
    deps.searches.append(SearchLog(query=query, filters=filters, labels=labels))
    if not passages:
        return "No passages matched this search."
    return "\n\n".join(
        _as_source(label, passage)
        for label, passage in zip(labels, passages, strict=True)
    )


def chat_model(openai: AsyncOpenAI, name: str | None = None) -> Model:
    """The model that writes answers, through OpenAI's Responses API, using the app's OpenAI
    client. `name` defaults to OPENAI_CHAT_MODEL; evals pass another to compare models."""
    return OpenAIResponsesModel(
        name or settings.openai_chat_model,
        provider=OpenAIProvider(openai_client=openai),
    )


@dataclass(frozen=True)
class AnswerDone:
    """The last thing answer_stream yields: the typed answer and what it cost."""

    answer: GroundedAnswer  # built from exactly the text that was streamed
    usage: RunUsage
    # True if the model wrote something and THEN searched (e.g. "Let me search…"). That text
    # was already streamed, so it's part of the answer. The instructions forbid it; step 26
    # counts how often it still happens.
    text_before_search: bool


async def answer_stream(
    model: Model,
    deps: DocumentAgentDeps,
    question: str,
    history: Sequence[ModelMessage] = (),
) -> AsyncIterator[str | AnswerDone]:
    """Run the agent. Yields the answer's text in pieces as it's written, then one AnswerDone.

    Every piece of text the model writes is streamed at once: the browser can't take text
    back. PydanticAI marks text as "final" from its first words, even when the model then
    calls a tool (checked with a fake model), so we can't hold back "Let me search…"
    without holding back every answer. Instead, the answer is exactly what was streamed.
    """
    shown: list[str] = []
    text_before_search = False
    async with agent.run_stream_events(
        question,
        model=model,
        deps=deps,
        message_history=list(history),
        model_settings=MODEL_SETTINGS,
        usage_limits=UsageLimits(request_limit=MAX_MODEL_CALLS),
    ) as events:
        async for event in events:
            if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                piece = event.part.content
                if text_before_search and shown and not shown[-1].endswith("\n\n"):
                    piece = "\n\n" + piece  # new paragraph after an earlier search
            elif isinstance(event, PartDeltaEvent) and isinstance(
                event.delta, TextPartDelta
            ):
                piece = event.delta.content_delta
            elif isinstance(event, FunctionToolCallEvent):
                text_before_search = text_before_search or bool(shown)
                continue
            elif isinstance(event, AgentRunResultEvent):
                answer = build_grounded_answer("".join(shown), deps.sources)
                yield AnswerDone(answer, event.result.usage, text_before_search)
                continue
            else:
                continue
            if piece:
                shown.append(piece)
                yield piece


def _as_source(label: str, passage: Passage) -> str:
    """One passage as the model reads it: label, where it's from, then its text."""
    if passage.page_start == passage.page_end:
        pages = f"page {passage.page_start}"
    else:
        pages = f"pages {passage.page_start}–{passage.page_end}"
    where = " · ".join(
        [
            passage.company,
            f"FY{passage.fiscal_year}",
            passage.section or "before Item 1",
            pages,
        ]
    )
    # The chunk's own first line is its header (same facts as `where`): skip it.
    text = passage.content.split("\n\n", 1)[-1]
    return f"[{label}] {where}\n{text}"
