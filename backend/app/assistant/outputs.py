"""The typed answer, built by OUR code from the model's text after it's complete.

The model writes plain text with [S3] markers (so it can stream word by word); here each
marker becomes a citation. Decided in docs/plans/step-23-assistant.md, decision 4.
"""

import re
from dataclasses import dataclass
from uuid import UUID

from app.assistant.deps import SourceRegistry

# The fixed sentences from instructions.md. An answer starting with one cites nothing.
NOT_ENOUGH_EVIDENCE = "The filings I have don't contain enough evidence to answer this."
NO_ADVICE = "I can't give investment advice."

# "[S3]", and also "[S3, S5]" in case the model groups labels in one bracket.
_MARKER = re.compile(r"\[(S\d+(?:\s*,\s*S\d+)*)\]")


@dataclass(frozen=True)
class Citation:
    label: str  # "S3", as written in the answer
    chunk_id: UUID
    ticker: str
    company: str
    fiscal_year: int
    section: str | None
    page_start: int | None
    page_end: int | None
    source_url: str


@dataclass(frozen=True)
class GroundedAnswer:
    answer: str  # the model's text, markers included
    citations: list[Citation]  # in order of first mention
    unknown_labels: list[str]  # markers that match no retrieved passage
    insufficient_evidence: bool  # starts with NOT_ENOUGH_EVIDENCE
    declined_advice: bool  # starts with NO_ADVICE


def build_grounded_answer(text: str, sources: SourceRegistry) -> GroundedAnswer:
    citations: list[Citation] = []
    unknown: list[str] = []
    for label in _labels_in_order(text):
        passage = sources.get(label)
        if passage is None:
            unknown.append(label)
            continue
        citations.append(
            Citation(
                label=label,
                chunk_id=passage.chunk_id,
                ticker=passage.ticker,
                company=passage.company,
                fiscal_year=passage.fiscal_year,
                section=passage.section,
                page_start=passage.page_start,
                page_end=passage.page_end,
                source_url=passage.source_url,
            )
        )
    opening = _straight_quotes(text.strip())
    return GroundedAnswer(
        answer=text,
        citations=citations,
        unknown_labels=unknown,
        insufficient_evidence=opening.startswith(NOT_ENOUGH_EVIDENCE),
        declined_advice=opening.startswith(NO_ADVICE),
    )


def strip_markers(text: str) -> str:
    """The text without [S#] markers: for old answers sent back as conversation history,
    where the labels would point at passages of a previous answer."""
    return re.sub(r"[ \t]*" + _MARKER.pattern, "", text)


def _labels_in_order(text: str) -> list[str]:
    seen: list[str] = []
    for group in _MARKER.findall(text):
        for label in re.split(r"\s*,\s*", group):
            if label not in seen:
                seen.append(label)
    return seen


def _straight_quotes(text: str) -> str:
    """Models sometimes write don’t with a curly apostrophe; compare without that difference."""
    return text.replace("’", "'")
