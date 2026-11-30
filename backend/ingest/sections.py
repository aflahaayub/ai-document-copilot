"""Find where each section ("Item 7. …") starts, using the filing's table of contents.

Heading formats differ between companies, but every table of contents links each Item to the
element where it starts (<a href="#id"> -> <… id="id">). Checked in step 12: for 560 of 560
Items in our 25 filings, this lands on the printed page the table of contents states.
"""

import re
from dataclasses import dataclass
from itertools import pairwise

from ingest.pages import Page, visible_text

_ROW = re.compile(r"<tr\b.*?</tr>", re.IGNORECASE | re.DOTALL)
_HREF = re.compile(r'href="#([^"]+)"', re.IGNORECASE)
_ITEM = re.compile(r"\bItem\s+(\d{1,2}[A-C]?)\b\.?", re.IGNORECASE)
_TRAILING_PAGE = re.compile(r"\s*\d{1,3}\s*$")
# The table of contents sits within the first few pages (cover, maybe a notice, then the ToC).
_TOC_PAGES = 4


@dataclass(frozen=True)
class SectionStart:
    position: int  # offset in the HTML where the section starts
    label: str  # e.g. "Item 7. Management's Discussion and Analysis of …"


@dataclass(frozen=True)
class TableOfContents:
    starts: list[SectionStart]  # every Item it links to, sorted by where it starts
    first_row: int  # offset of its first Item row in the HTML
    last_row: int  # offset of its last Item row


def find_table_of_contents(html: str, pages: list[Page]) -> TableOfContents:
    """The table of contents' Item links, and where in the HTML the table of contents is."""
    search_end = pages[min(_TOC_PAGES, len(pages)) - 1].end
    targets: dict[str, tuple[str, str]] = {}  # item -> (anchor id, label)
    row_positions = []
    for row in _ROW.finditer(html, 0, search_end):
        text, hrefs = visible_text(row.group(0)), _HREF.findall(row.group(0))
        item = _ITEM.search(text)
        if item and hrefs and _TRAILING_PAGE.search(text):
            label = _label(text[item.start() :])
            targets.setdefault(item.group(1).upper(), (hrefs[0], label))
            row_positions.append(row.start())
    if not targets:
        raise ValueError("No table of contents with Item links found")

    starts = [
        SectionStart(_start_of(html, pages, anchor), label)
        for anchor, label in targets.values()
    ]
    return TableOfContents(
        starts=sorted(starts, key=lambda s: s.position),
        first_row=row_positions[0],
        last_row=row_positions[-1],
    )


def _label(row_text: str) -> str:
    """'Item 7. Management's … Operations 20' -> 'Item 7. Management's … Operations'."""
    text = _TRAILING_PAGE.sub("", row_text)
    # Some tables put "Item 7." and the title in separate cells without the period.
    return re.sub(
        r"^(Item\s+\d{1,2}[A-C]?)\.?\s*", r"\1. ", text, flags=re.IGNORECASE
    ).strip()


def _start_of(html: str, pages: list[Page], anchor: str) -> int:
    position = html.find(f'id="{anchor}"')
    if position < 0:
        raise ValueError(
            f"Table of contents links to #{anchor}, but no element has that id"
        )
    tag_start = html.rfind("<", 0, position)
    tag_end = html.find(">", position) + 1
    # An Item that starts at the top of a page has its target as an empty element just before
    # the previous page's page break. No text between the target and the break -> the section
    # really starts at the beginning of the next page.
    for current, following in pairwise(pages):
        if current.start <= tag_start < current.end and not visible_text(
            html[tag_end : current.end]
        ):
            return following.start
    return tag_start
