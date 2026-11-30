"""Chunking tests. Tokens are counted as words, so every limit can be checked by eye."""

from datetime import date
from pathlib import Path

from ingest.chunks import chunk_document, filing_label, header_line
from ingest.document import Document, Segment
from ingest.manifest import Filing


def words(text: str) -> int:
    return len(text.split())


def document(*segments: tuple[int, str | None, str]) -> Document:
    return Document(
        segments=[
            Segment(page, section, markdown) for page, section, markdown in segments
        ],
        section_count=2,
    )


def body(chunk) -> str:
    """The chunk's text without its header line."""
    return chunk.content.split("\n\n", 1)[1]


def sentences(count: int, start: int = 1) -> str:
    return " ".join(
        f"Sentence number {n} is here." for n in range(start, start + count)
    )


def test_a_small_section_is_one_chunk_with_a_header():
    doc = document((7, "Item 1. Business", "We make phones.\n\nWe sell them."))
    [chunk] = chunk_document(doc, "ACME", words)
    assert (
        chunk.content
        == "ACME · Item 1. Business · page 7\n\nWe make phones.\n\nWe sell them."
    )
    assert (chunk.index, chunk.section, chunk.page_start, chunk.page_end) == (
        0,
        "Item 1. Business",
        7,
        7,
    )
    assert chunk.token_count == words(chunk.content)


def test_chunks_stay_within_the_budget_and_are_never_empty():
    paragraphs = "\n\n".join(sentences(3, start=n * 3) for n in range(20))
    chunks = chunk_document(
        document((1, "Item 1", paragraphs)), "ACME", words, budget=40, overlap=8
    )
    assert len(chunks) > 1
    assert all(chunk.token_count <= 40 for chunk in chunks)
    assert all(body(chunk).strip() for chunk in chunks)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_chunks_never_cross_a_section_and_a_section_starts_without_overlap():
    doc = document(
        (1, "Item 1", sentences(12)),
        (1, "Item 2", "Item 2 starts here. " + sentences(3, start=50)),
    )
    chunks = chunk_document(doc, "ACME", words, budget=40, overlap=8)
    item_2 = [chunk for chunk in chunks if chunk.section == "Item 2"]
    assert len(item_2) == 1
    assert body(item_2[0]).startswith("Item 2 starts here.")
    assert all(
        "Item 2 starts" not in chunk.content
        for chunk in chunks
        if chunk.section == "Item 1"
    )


def test_a_chunk_across_a_page_break_has_both_pages():
    doc = document((22, "Item 7", "End of page 22."), (23, "Item 7", "Top of page 23."))
    [chunk] = chunk_document(doc, "ACME", words)
    assert (chunk.page_start, chunk.page_end) == (22, 23)
    assert chunk.content.startswith("ACME · Item 7 · pages 22–23\n\n")


def test_the_next_chunk_starts_with_the_last_sentence_and_counts_its_page():
    doc = document(
        (22, "Item 7", sentences(6)),
        (23, "Item 7", sentences(4, start=100)),
    )
    first, second = chunk_document(doc, "ACME", words, budget=40, overlap=6)
    assert body(second).startswith("Sentence number 6 is here.\n\nSentence number 100")
    assert (first.page_start, first.page_end) == (22, 22)
    assert (second.page_start, second.page_end) == (
        22,
        23,
    )  # the overlap is from page 22


def test_a_heading_at_the_end_of_a_chunk_moves_to_the_next_one():
    text = "\n\n".join(
        [sentences(6), "Markets and Distribution", sentences(4, start=100)]
    )
    first, second = chunk_document(
        document((1, "Item 1", text)), "ACME", words, budget=40
    )
    assert body(first).endswith("Sentence number 6 is here.")
    assert body(second).startswith("Markets and Distribution\n\nSentence number 100")


def test_no_overlap_after_a_table():
    table = "\n".join(
        f"| Row {n} | {n} |" for n in range(4)
    )  # 20 words: fits one chunk
    doc = document((1, "Item 8", table), (2, "Item 8", sentences(4)))
    chunks = chunk_document(doc, "ACME", words, budget=40, overlap=10)
    assert body(chunks[1]).startswith("Sentence number 1 is here.")


def test_a_split_table_repeats_its_header_rows():
    rows = [f"| Product {n} | {n},000 | {n},500 |" for n in range(30)]
    table = "\n".join(["| Years ended |", "| 2024 | 2023 |", *rows])
    chunks = chunk_document(
        document((5, "Item 8", table)), "ACME", words, budget=50, overlap=10
    )
    assert len(chunks) > 1
    assert all(
        body(chunk).startswith("| Years ended |\n| 2024 | 2023 |\n| Product")
        for chunk in chunks
    )
    assert (
        sum(body(chunk).count("| Product") for chunk in chunks) == 30
    )  # no row lost or doubled


def test_a_table_continued_from_the_previous_page_has_no_header_to_repeat():
    rows = [f"| 4.{n} | Supplemental Indenture number {n} |" for n in range(30)]
    chunks = chunk_document(
        document((90, "Item 15", "\n".join(rows))), "ACME", words, budget=50, overlap=10
    )
    assert len(chunks) > 1
    assert body(chunks[1]).count("| 4.0 |") == 0


def test_a_long_paragraph_splits_at_sentence_ends():
    chunks = chunk_document(
        document((1, "Item 1", sentences(20))), "ACME", words, budget=30, overlap=0
    )
    assert len(chunks) > 1
    assert all(body(chunk).endswith("is here.") for chunk in chunks)


def test_a_very_long_sentence_splits_between_words_never_inside_one():
    sentence = " ".join(f"word{n}" for n in range(100)) + "."
    chunks = chunk_document(
        document((1, "Item 1", sentence)), "ACME", words, budget=30, overlap=0
    )
    assert len(chunks) > 1
    assert all(chunk.token_count <= 30 for chunk in chunks)
    assert " ".join(body(chunk) for chunk in chunks) == sentence


def test_header_line():
    assert header_line("ACME", "Item 7", 3, 3) == "ACME · Item 7 · page 3"
    assert header_line("ACME", None, 3, 4) == "ACME · pages 3–4"


def test_filing_label():
    filing = Filing(
        ticker="AAPL",
        cik="320193",
        form_type="10-K",
        filing_date=date(2024, 11, 1),
        report_date=date(2024, 9, 28),
        accession_number="0000320193-24-000123",
        source_url="https://www.sec.gov/",
        path=Path("aapl.htm"),
    )
    assert (
        filing_label(filing)
        == "Apple Inc. (AAPL) · Form 10-K, fiscal year ended 2024-09-28"
    )
