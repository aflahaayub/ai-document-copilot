"""[S#] markers -> citations, and the fixed sentences. Pure functions: no model, no database."""

from uuid import uuid4

from app.assistant.deps import SourceRegistry
from app.assistant.outputs import build_grounded_answer, strip_markers
from app.retrieval.retriever import Passage


def passage(page: int) -> Passage:
    return Passage(
        chunk_id=uuid4(),
        ticker="AMZN",
        company="Amazon.com, Inc.",
        fiscal_year=2023,
        form_type="10-K",
        section="Item 7",
        page_start=page,
        page_end=page,
        source_url="https://www.sec.gov/x",
        content="header\n\ntext",
        vector_rank=1,
        keyword_rank=1,
        rrf_score=0.03,
    )


def registry(count: int) -> SourceRegistry:
    sources = SourceRegistry()
    for page in range(1, count + 1):
        sources.add(passage(page))
    return sources


def test_each_marker_becomes_a_citation_in_order_of_first_mention():
    answer = build_grounded_answer("Up 13% [S2]. Costs rose [S1][S2].", registry(3))
    assert [c.label for c in answer.citations] == ["S2", "S1"]
    assert [c.page_start for c in answer.citations] == [2, 1]
    assert answer.unknown_labels == []


def test_grouped_labels_in_one_bracket_count_too():
    answer = build_grounded_answer("Both say so [S1, S3].", registry(3))
    assert [c.label for c in answer.citations] == ["S1", "S3"]


def test_a_label_that_was_never_retrieved_is_reported_not_cited():
    answer = build_grounded_answer("Made up [S9].", registry(2))
    assert answer.citations == []
    assert answer.unknown_labels == ["S9"]


def test_the_fixed_sentences_are_recognised_even_with_a_curly_apostrophe():
    no_evidence = build_grounded_answer(
        "The filings I have don’t contain enough evidence to answer this. They cover…",
        registry(0),
    )
    assert no_evidence.insufficient_evidence and not no_evidence.declined_advice
    advice = build_grounded_answer("I can't give investment advice. But…", registry(0))
    assert advice.declined_advice and not advice.insufficient_evidence


def test_registry_labels_count_up_and_a_passage_found_twice_keeps_its_label():
    sources = SourceRegistry()
    first, second = passage(1), passage(2)
    assert [sources.add(first), sources.add(second), sources.add(first)] == [
        "S1",
        "S2",
        "S1",
    ]
    assert len(sources) == 2


def test_strip_markers_for_conversation_history():
    assert strip_markers("Up 13% [S2]. Costs rose [S1][S2].") == "Up 13%. Costs rose."
