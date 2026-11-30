"""Turn a piece of a filing's HTML into clean Markdown."""

import re

from markdownify import markdownify

# The inline-XBRL header: hidden machine-readable data, not text. Exactly one per filing.
# (Removed as <ix:header>…</ix:header>, not as its display:none <div>: one filing nests a <div>
# inside it, which would end a simple "<div …>…</div>" match too early.)
_XBRL_HEADER = re.compile(r"<ix:header>.*?</ix:header>", re.IGNORECASE | re.DOTALL)
# A run of empty table cells ("| | |  |") -> one separator. The filings use invisible spacer
# columns, so ≈40% of table separators were empty cells (measured in step 12).
_EMPTY_CELLS = re.compile(r"\|(?:\s*\|)+")
# The "| --- | --- |" row markdownify adds under a table's first row. After collapsing empty
# cells the columns no longer line up, so it carries no meaning; neither do fully empty rows.
_SEPARATOR_ROW = re.compile(r"^\|[\s|:-]*-[\s|:-]*$")
_BLANK_LINES = re.compile(r"\n{3,}")
# A link to a spot inside the HTML ("see [Note 5](#i3f…)"): the target means nothing outside
# the HTML page, so keep only the link text.
_INTERNAL_LINK = re.compile(r"\[([^\]]*)\]\(#[^)]*\)")
# Navigation and running headers at the top of a page, repeated on most pages (counted on all
# 25 filings: a "Table of Contents" link on ~400 pages each at NVIDIA and Amazon, and on almost
# every Google page as "| Table of Contents | Alphabet Inc. |"; "PART II" / "Item 7" lines at
# the top of most Microsoft pages). A real heading has a title ("ITEM 7. MANAGEMENT'S …").
_PAGE_HEADER_LINE = re.compile(
    r"^(?:\|?\s*Table of Contents\s*(?:\|.*)?|PART\s+[IVX]+|Item\s+\d{1,2}[A-C]?)$",
    re.IGNORECASE,
)
# Running headers are at most this many lines (Microsoft: "PART II", "Item 7").
_MAX_HEADER_LINES = 3


def remove_xbrl_header(html: str) -> str:
    return _XBRL_HEADER.sub("", html)


def to_markdown(html: str) -> str:
    markdown = _INTERNAL_LINK.sub(r"\1", markdownify(html, heading_style="ATX"))
    lines = []
    for line in markdown.splitlines():
        if line.startswith("|"):
            line = _EMPTY_CELLS.sub("|", line).strip()
            if line == "|" or _SEPARATOR_ROW.match(line):
                continue  # an empty row, or a header separator that no longer lines up
        lines.append(line.rstrip())
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def remove_page_header(markdown: str) -> str:
    """Drop navigation / running-header lines from the top of a page (see _PAGE_HEADER_LINE)."""
    lines = markdown.splitlines()
    kept_from, seen = 0, 0
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if seen == _MAX_HEADER_LINES or not _PAGE_HEADER_LINE.match(line.strip()):
            break
        seen += 1
        kept_from = index + 1
    return "\n".join(lines[kept_from:]).strip()


def remove_page_footer(markdown: str, page_number: int) -> str:
    """Drop the page footer: the last line, if it's just the page number.

    Footers look like "23", "23." or "Apple Inc. | 2024 Form 10-K | 23". Only a short last
    line ending in exactly this page number is removed, so real text is never lost.
    """
    lines = markdown.rstrip().splitlines()
    if not lines:
        return markdown
    footer = re.compile(rf"^(?:.{{0,60}}\|\s*)?{page_number}\.?$")
    if footer.match(lines[-1].strip()):
        lines = lines[:-1]
    return "\n".join(lines).rstrip()
