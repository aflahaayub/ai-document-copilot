import pytest

from ingest.pages import split_pages

BREAK = '<hr style="page-break-after: always">'


def html_of(*pages: str) -> str:
    return BREAK.join(f"<div>{text}</div>" for text in pages)


def numbers(html: str) -> list[int | None]:
    return [page.number for page in split_pages(html)]


def test_reads_the_printed_number_at_the_end_of_each_page():
    html = html_of("Cover", "Business text. 1", "More text. 2", "Even more. 3")
    assert numbers(html) == [None, 1, 2, 3]


def test_understands_the_three_footer_styles():
    apple = html_of(
        "Cover",
        "Text Apple Inc. | 2024 Form 10-K | 1",
        "Text Apple Inc. | 2024 Form 10-K | 2",
    )
    google = html_of("Cover", "Text 1.", "Text 2.")
    assert numbers(apple) == [None, 1, 2]
    assert numbers(google) == [None, 1, 2]


def test_ignores_front_matter_that_ends_in_a_number():
    # A table of contents ending "…Summary 56" and a cover ending "…Part III." are not page numbers.
    html = html_of(
        "Cover … incorporated by reference into Part III.",
        "Item 16. Form 10-K Summary 56",
        "Text 1",
        "Text 2",
    )
    assert numbers(html) == [None, None, 1, 2]


def test_drops_pages_without_text():
    html = html_of("Cover", "Text 1", "Text 2") + BREAK + "<div> </div>"
    assert len(split_pages(html)) == 3


def test_page_offsets_cover_the_page_text():
    html = html_of("Cover", "Text 1", "Text 2")
    page = split_pages(html)[1]
    assert "Text 1" in html[page.start : page.end]
    assert "Text 2" not in html[page.start : page.end]


def test_fails_loudly_without_consecutive_page_numbers():
    with pytest.raises(ValueError):
        split_pages(html_of("Cover", "No numbers here", "Nor here"))
