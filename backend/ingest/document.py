"""One filing -> labelled Markdown: every piece knows its printed page and its section."""

from dataclasses import dataclass

from ingest.markdown import (
    remove_page_footer,
    remove_page_header,
    remove_xbrl_header,
    to_markdown,
)
from ingest.pages import split_pages
from ingest.sections import SectionStart, find_table_of_contents


@dataclass(frozen=True)
class Segment:
    """A piece of one printed page that belongs to one section."""

    page: int  # printed page number
    # None for text before the first Item (e.g. a forward-looking statements notice).
    section: str | None
    markdown: str


@dataclass(frozen=True)
class Document:
    segments: list[Segment]
    section_count: int

    @property
    def markdown(self) -> str:
        """The whole filing as Markdown, with section headings and page markers.

        The markers make the stored text self-describing: it could be re-chunked later from
        the database alone. Format: "<!-- page 23 -->" and "## Item 7. …".
        """
        parts, page, section = [], None, None
        for segment in self.segments:
            if segment.page != page:
                parts.append(f"<!-- page {segment.page} -->")
                page = segment.page
            if segment.section != section and segment.section is not None:
                parts.append(f"## {segment.section}")
                section = segment.section
            parts.append(segment.markdown)
        return "\n\n".join(parts)


def build_document(html: str) -> Document:
    html = remove_xbrl_header(html)
    pages = split_pages(html)
    toc = find_table_of_contents(html, pages)
    starts = toc.starts

    segments = []
    for page in pages:
        if page.number is None:
            continue  # unnumbered front matter (cover): can't be cited by page
        if page.start <= toc.last_row and toc.first_row < page.end:
            continue  # the table of contents itself: navigation, not content (even if numbered)
        pieces = _split_at_section_starts(page.start, page.end, starts)
        for index, (start, end, section) in enumerate(pieces):
            markdown = to_markdown(html[start:end])
            if index == 0:
                markdown = remove_page_header(markdown)
            if index == len(pieces) - 1:
                markdown = remove_page_footer(markdown, page.number)
            if markdown:
                segments.append(
                    Segment(page=page.number, section=section, markdown=markdown)
                )
    return Document(segments=segments, section_count=len(starts))


def _split_at_section_starts(
    start: int, end: int, starts: list[SectionStart]
) -> list[tuple[int, int, str | None]]:
    """Cut [start, end) wherever a section starts inside it; label each piece."""
    current = None
    for s in starts:
        if s.position <= start:
            current = s.label
    cuts = [s for s in starts if start < s.position < end]
    pieces, piece_start = [], start
    for s in cuts:
        pieces.append((piece_start, s.position, current))
        piece_start, current = s.position, s.label
    pieces.append((piece_start, end, current))
    return pieces
