"""Split a filing's HTML into printed pages and read each page's printed number.

Every page ends with <hr style="page-break-after: always">, and the last text before it is
the printed page number ("| 23", "23" or "23."). See docs/data-notes.md, step 12 findings.
"""

import html as htmllib
import re
from dataclasses import dataclass

PAGE_BREAK = re.compile(
    r"<hr[^>]*page-break-(?:after|before):\s*always[^>]*>", re.IGNORECASE
)
_TAG = re.compile(r"<[^>]+>")
# The last token of a page's text: "23", "23." or "| 23" (Apple's footer ends "… 10-K | 23").
_PAGE_NUMBER = re.compile(r"(?:\|\s*)?\b(\d{1,3})\.?\s*$")


@dataclass(frozen=True)
class Page:
    start: int  # offset of the page's first character in the HTML
    end: (
        int  # offset just after the page's last character (where its page break begins)
    )
    number: int | None  # the printed page number; None for unnumbered front matter


def visible_text(html: str) -> str:
    """The text a reader sees: tags removed, HTML codes decoded, whitespace collapsed."""
    return " ".join(htmllib.unescape(_TAG.sub(" ", html)).replace("\xa0", " ").split())


def split_pages(html: str) -> list[Page]:
    """The filing's pages in order, with printed numbers. Pages without text are dropped."""
    bounds, start = [], 0
    for match in PAGE_BREAK.finditer(html):
        bounds.append((start, match.start()))
        start = match.end()
    bounds.append((start, len(html)))
    bounds = [(s, e) for s, e in bounds if visible_text(html[s:e])]

    raw_numbers = [_last_number(visible_text(html[s:e])) for s, e in bounds]
    first = _first_numbered(raw_numbers)
    return [
        Page(start=s, end=e, number=raw_numbers[i] if i >= first else None)
        for i, (s, e) in enumerate(bounds)
    ]


def _last_number(text: str) -> int | None:
    match = _PAGE_NUMBER.search(text[-40:])
    return int(match.group(1)) if match else None


def _first_numbered(numbers: list[int | None]) -> int:
    """Index of the first real numbered page: the first number followed by number + 1.

    Earlier numbers are front matter that happens to end in a number (a table of contents
    ending "…Summary 56", a cover page ending "…Part III."), so they're ignored.
    """
    for i in range(len(numbers) - 1):
        current, following = numbers[i], numbers[i + 1]
        if current is not None and following == current + 1:
            return i
    raise ValueError(
        "No run of consecutive page numbers found; is this a 10-K page layout?"
    )
