import pytest

from ingest.pages import split_pages
from ingest.sections import find_table_of_contents

BREAK = '<hr style="page-break-after: always">'

TOC = (
    "<table>"
    '<tr><td><a href="#i1">Item 1.</a></td><td><a href="#i1">Business</a></td><td><a href="#i1">1</a></td></tr>'
    '<tr><td><a href="#i1a">Item\xa01A.</a></td><td><a href="#i1a">Risk Factors</a></td><td><a href="#i1a">2</a></td></tr>'
    "</table>"
)


def filing(page1: str, page2: str) -> str:
    return BREAK.join([f"<div>Cover {TOC}</div>", page1, page2])


def test_finds_a_section_that_starts_mid_page():
    html = filing(
        '<div id="i1"></div><div>Item 1. Business text. 1</div>',
        '<div>End of business.</div><div id="i1a"></div><div>Item 1A. Risk Factors text. 2</div>',
    )
    starts = find_table_of_contents(html, split_pages(html)).starts
    assert [s.label for s in starts] == ["Item 1. Business", "Item 1A. Risk Factors"]
    assert html[starts[1].position :].startswith('<div id="i1a">')


def test_empty_target_before_a_page_break_means_the_next_page():
    # Item 1A starts at the top of page 2: its target sits at the very end of page 1.
    html = filing(
        '<div id="i1"></div><div>Item 1. Business text. 1</div><div id="i1a"></div>',
        "<div>Item 1A. Risk Factors text. 2</div>",
    )
    pages = split_pages(html)
    starts = find_table_of_contents(html, pages).starts
    assert starts[1].position == pages[2].start


def test_fails_loudly_when_a_link_target_is_missing():
    html = filing(
        '<div id="i1"></div><div>Item 1. Business. 1</div>',
        "<div>Risk factors. 2</div>",
    )
    with pytest.raises(ValueError, match="i1a"):
        find_table_of_contents(html, split_pages(html))
