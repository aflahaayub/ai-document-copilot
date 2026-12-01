"""The agent's loop with a FAKE model (PydanticAI's FunctionModel) and a fake search:
no OpenAI, no database. Checks the plumbing (tool call -> labelled passages -> streamed
text -> citations), not the real model's judgement; that's step 26."""

import asyncio
import json
from uuid import uuid4

from pydantic_ai.messages import ModelRequest, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from app.assistant.agent import MAX_SEARCHES, AnswerDone, answer_stream
from app.assistant.deps import DocumentAgentDeps
from app.retrieval.queries import Filters
from app.retrieval.retriever import Passage


def passage(page: int) -> Passage:
    return Passage(
        chunk_id=uuid4(),
        ticker="AMZN",
        company="Amazon.com, Inc.",
        fiscal_year=2023,
        form_type="10-K",
        section="Item 7. MD&A",
        page_start=page,
        page_end=page,
        source_url="https://www.sec.gov/x",
        content=f"Amazon.com, Inc. (AMZN) · header\n\nText of page {page}.",
        vector_rank=1,
        keyword_rank=1,
        rrf_score=0.03,
    )


class FakeSearch:
    """Returns 2 new passages per call and remembers what it was asked."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Filters]] = []

    async def __call__(self, query: str, filters: Filters) -> list[Passage]:
        self.calls.append((query, filters))
        page = 2 * len(self.calls)
        return [passage(page - 1), passage(page)]


def parts_of(messages, kind):
    return [
        part
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, kind)
    ]


def tool_call(args: dict, call_id: str = "c1"):
    return {0: DeltaToolCall("search_filings", json.dumps(args), tool_call_id=call_id)}


def run(model: FunctionModel, deps: DocumentAgentDeps) -> tuple[list[str], AnswerDone]:
    async def collect():
        pieces, done = [], None
        async for item in answer_stream(
            model, deps, "How did AWS sales change in 2023?"
        ):
            if isinstance(item, AnswerDone):
                done = item
            else:
                pieces.append(item)
        return pieces, done

    return asyncio.run(collect())


def test_search_then_a_cited_answer():
    seen_by_model: list[str] = []

    async def model(messages, info):
        results = parts_of(messages, ToolReturnPart)
        if not results:
            yield tool_call(
                {"query": "AWS sales", "companies": ["AMZN"], "fiscal_years": [2023]}
            )
        else:
            seen_by_model.append(results[-1].content)
            yield "AWS sales grew 13% "
            yield "[S2]."

    search = FakeSearch()
    deps = DocumentAgentDeps(search=search)
    pieces, done = run(FunctionModel(stream_function=model), deps)

    assert search.calls == [
        ("AWS sales", Filters(tickers=["AMZN"], fiscal_years=[2023]))
    ]
    # The model reads each passage with its label and where it's from, not the chunk's header.
    assert seen_by_model[0].startswith(
        "[S1] Amazon.com, Inc. · FY2023 · Item 7. MD&A · page 1\nText of page 1."
    )
    assert "[S2]" in seen_by_model[0] and "header" not in seen_by_model[0]
    # Streamed in pieces, and the answer is exactly what was streamed.
    assert "".join(pieces) == "AWS sales grew 13% [S2]." == done.answer.answer
    [citation] = done.answer.citations
    assert (citation.label, citation.page_start) == ("S2", 2)
    assert done.text_before_search is False
    assert done.usage.requests == 2


def test_a_ticker_we_dont_have_is_rejected_before_searching():
    calls = 0

    async def model(messages, info):
        nonlocal calls
        calls += 1
        if (
            calls == 1
        ):  # the 2nd call is after PydanticAI told the model "TSLA" isn't allowed
            yield tool_call({"query": "Tesla deliveries", "companies": ["TSLA"]})
        else:
            yield "The filings I have don't contain enough evidence to answer this."

    search = FakeSearch()
    _, done = run(
        FunctionModel(stream_function=model), DocumentAgentDeps(search=search)
    )
    assert search.calls == []
    assert done.answer.insufficient_evidence


def test_searches_stop_at_the_limit():
    calls = 0

    async def model(messages, info):
        nonlocal calls
        calls += 1
        if calls <= MAX_SEARCHES + 1:
            yield tool_call({"query": f"try {calls}"}, call_id=f"c{calls}")
        else:
            yield "Done [S1]."

    search = FakeSearch()
    run(FunctionModel(stream_function=model), DocumentAgentDeps(search=search))
    # The model asked for MAX_SEARCHES + 1 searches; the last got "limit reached" instead.
    assert len(search.calls) == MAX_SEARCHES


def test_text_before_a_search_is_kept_and_reported():
    async def model(messages, info):
        if not parts_of(messages, ToolReturnPart):
            yield "Let me search."
            yield tool_call({"query": "AWS"})
        else:
            yield "AWS grew [S1]."

    pieces, done = run(
        FunctionModel(stream_function=model), DocumentAgentDeps(search=FakeSearch())
    )
    assert "".join(pieces) == "Let me search.\n\nAWS grew [S1]." == done.answer.answer
    assert done.text_before_search is True
