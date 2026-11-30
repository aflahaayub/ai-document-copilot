"""Labelled Markdown segments -> chunks of at most CHUNK_TOKENS tokens, ready to embed.

Decided in docs/plans/step-13-ingestion.md (size, overlap, header) and
docs/plans/step-15-chunking.md (the details).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import groupby

from ingest.document import Document
from ingest.manifest import Filing

CHUNK_TOKENS = 800  # the whole chunk: header + overlap + text
OVERLAP_TOKENS = 100
# A heading at the end of a chunk moves to the next one, where its content is. Statement
# titles take up to 3 lines ("NVIDIA CORPORATION AND SUBSIDIARIES" / "CONSOLIDATED BALANCE
# SHEETS" / "(In millions)").
_MAX_MOVED_HEADINGS = 3
_MAX_HEADING_WORDS = (
    20  # chosen: fits units lines like "(In millions, except number of shares, …)"
)

# manifest.json only has tickers; the header names the company for the embedding and search.
COMPANY_NAMES = {
    "AAPL": "Apple Inc.",
    "AMZN": "Amazon.com, Inc.",
    "GOOGL": "Alphabet Inc.",
    "MSFT": "Microsoft Corporation",
    "NVDA": "NVIDIA Corporation",
}

# A sentence ends at ".", "!" or "?" (maybe followed by a closing quote or bracket), then
# whitespace, then a capital, digit, opening quote or bracket. It misfires after abbreviations
# ("U.S. Government"); that only moves an overlap or split point, always to a word boundary.
_SENTENCE_END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”’)]))\s+(?=[A-Z0-9\"“(])")
# A table's first cell that is a number ("4.6", "10.7+") is data, e.g. an exhibit list
# continued from the previous page: that table has no header row to repeat.
_NUMBER_CELL = re.compile(r"^\d+(?:\.\d+)*\W*$")

CountTokens = Callable[[str], int]


@dataclass(frozen=True)
class Chunk:
    index: int
    content: str  # header line + blank line + text
    section: str | None
    page_start: int
    page_end: int
    token_count: int


@dataclass(frozen=True)
class _Block:
    """A paragraph or a table: text between blank lines, always on one page."""

    page: int
    text: str

    @property
    def is_table(self) -> bool:
        return self.text.startswith("|")


def filing_label(filing: Filing) -> str:
    """e.g. "Apple Inc. (AAPL) · Form 10-K, fiscal year ended 2024-09-28"."""
    name = COMPANY_NAMES[filing.ticker]
    return f"{name} ({filing.ticker}) · Form {filing.form_type}, fiscal year ended {filing.report_date}"


def chunk_document(
    document: Document,
    label: str,
    count_tokens: CountTokens,
    budget: int = CHUNK_TOKENS,
    overlap: int = OVERLAP_TOKENS,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    # Consecutive segments with the same section: a chunk never takes text from two sections.
    for section, segments in groupby(document.segments, key=lambda s: s.section):
        blocks = [
            _Block(segment.page, text.strip())
            for segment in segments
            for text in segment.markdown.split("\n\n")
            if text.strip()
        ]
        for blocks_in_chunk in _pack(
            blocks, label, section, count_tokens, budget, overlap
        ):
            content = _render(label, section, blocks_in_chunk)
            pages = [block.page for block in blocks_in_chunk]
            chunks.append(
                Chunk(
                    index=len(chunks),
                    content=content,
                    section=section,
                    page_start=min(pages),
                    page_end=max(pages),
                    token_count=count_tokens(content),
                )
            )
    return chunks


def header_line(label: str, section: str | None, page_start: int, page_end: int) -> str:
    pages = (
        f"page {page_start}"
        if page_start == page_end
        else f"pages {page_start}–{page_end}"
    )
    return " · ".join(part for part in (label, section, pages) if part)


def _render(label: str, section: str | None, blocks: list[_Block]) -> str:
    pages = [block.page for block in blocks]
    header = header_line(label, section, min(pages), max(pages))
    return "\n\n".join([header, *(block.text for block in blocks)])


def _pack(
    blocks: list[_Block],
    label: str,
    section: str | None,
    count_tokens: CountTokens,
    budget: int,
    overlap: int,
) -> list[list[_Block]]:
    """Fill chunks with whole blocks, in order.

    Each new chunk starts with the headings that ended the previous one (they belong to
    what follows them), or else with an overlap of the previous chunk's last sentences.
    """

    def fits(candidate: list[_Block], limit: int = budget) -> bool:
        # Count the real text, header included: token counts of parts don't add up exactly.
        return count_tokens(_render(label, section, candidate)) <= limit

    def leaves_room(candidate: list[_Block]) -> bool:
        # Pieces of a split block leave room for the headings or overlap carried in front.
        return fits(candidate, budget - overlap)

    chunks: list[list[_Block]] = []
    current: list[_Block] = []
    # How many blocks at the start of `current` were repeated or moved from the last chunk.
    carried_count = 0
    for big_block in blocks:
        pieces = [big_block] if fits([big_block]) else _split(big_block, leaves_room)
        for block in pieces:
            if fits([*current, block]):
                current.append(block)
                continue
            if not current:  # only an unsplittable over-budget "word"; keep it, alone
                chunks.append([block])
                continue
            headings = _trailing_headings(current[carried_count:])
            keeps_own_text = len(headings) < len(current) - carried_count
            if headings and keeps_own_text and fits([*headings, block]):
                current = current[: -len(headings)]
                carried = headings
            else:
                carried = _overlap(current[-1], count_tokens, overlap)
            chunks.append(current)
            current = [*carried, block] if fits([*carried, block]) else [block]
            carried_count = len(current) - 1
    if current:
        chunks.append(current)
    return chunks


def _trailing_headings(blocks: list[_Block]) -> list[_Block]:
    """The heading-like blocks at the end, at most _MAX_MOVED_HEADINGS."""
    count = 0
    while count < min(_MAX_MOVED_HEADINGS, len(blocks)) and _is_heading(
        blocks[-1 - count]
    ):
        count += 1
    return blocks[len(blocks) - count :]


def _is_heading(block: _Block) -> bool:
    """A short one-line title: "Markets and Distribution", "PART II", "(In millions)".

    A line ending in "." is never one, even a short one: "See accompanying notes." ends the
    statement before it. (That leaves "Apple Inc." behind too; the chunk header names the
    company anyway.)
    """
    if block.is_table or "\n" in block.text or block.text.endswith("."):
        return False
    return len(block.text.split()) <= _MAX_HEADING_WORDS


def _overlap(last: _Block, count_tokens: CountTokens, overlap: int) -> list[_Block]:
    """The last whole sentences of a paragraph, up to `overlap` tokens. None from a table."""
    if last.is_table:
        return []
    kept: list[str] = []
    for sentence in reversed(_SENTENCE_END.split(last.text)):
        if count_tokens(" ".join([sentence, *kept])) > overlap:
            break
        kept.insert(0, sentence)
    return [_Block(last.page, " ".join(kept))] if kept else []


def _split(block: _Block, fits: Callable[[list[_Block]], bool]) -> list[_Block]:
    """Split a block too big for one chunk: tables by rows, text by sentences."""

    def fits_alone(text: str) -> bool:
        return fits([_Block(block.page, text)])

    if block.is_table:
        rows = block.text.splitlines()
        header = _table_header(rows)
        texts = _fill(rows[len(header) :], "\n", fits_alone, prefix=header)
    else:
        texts = _fill(_SENTENCE_END.split(block.text), " ", fits_alone)
    return [_Block(block.page, text) for text in texts]


def _table_header(rows: list[str]) -> list[str]:
    """The rows to repeat at the top of every piece of a split table.

    Measured on the 116 tables over 700 tokens: a one-cell first row is a title
    ("Years ended", "(In millions)", "Incorporated by Reference") and the dates or column
    names follow on the next row; otherwise the first row holds the column names.
    """
    first_cells = [cell.strip() for cell in rows[0].strip("|").split("|")]
    if _NUMBER_CELL.match(first_cells[0]):
        return []
    return rows[:2] if len(first_cells) == 1 else rows[:1]


def _fill(
    parts: list[str],
    separator: str,
    fits: Callable[[str], bool],
    prefix: list[str] | None = None,
    split_words: bool = True,
) -> list[str]:
    """Join parts into as few pieces as fit; each piece starts with `prefix`.

    A part too big on its own is split between words (never inside a word).
    """
    prefix = prefix or []
    pieces: list[str] = []
    current: list[str] = []
    for part in parts:
        if fits(separator.join([*prefix, *current, part])):
            current.append(part)
            continue
        if current:
            pieces.append(separator.join([*prefix, *current]))
            current = []
            if fits(separator.join([*prefix, part])):
                current = [part]
                continue
        if split_words:
            pieces.extend(_fill(part.split(" "), " ", fits, split_words=False))
        else:
            pieces.append(part)  # a single "word" over the budget: can't split further
    if current:
        pieces.append(separator.join([*prefix, *current]))
    return pieces
