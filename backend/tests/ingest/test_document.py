from ingest.document import build_document

BREAK = '<hr style="page-break-after: always">'

TOC = (
    "<table>"
    '<tr><td><a href="#i1">Item 1.</a></td><td><a href="#i1">Business</a></td><td>1</td></tr>'
    '<tr><td><a href="#i1a">Item 1A.</a></td><td><a href="#i1a">Risk Factors</a></td><td>2</td></tr>'
    "</table>"
)

FILING = BREAK.join(
    [
        f"<div>Cover page {TOC}</div>",
        '<p>Forward-looking statements.</p><div id="i1"></div><p>Item 1. Business</p><p>We make phones.</p><p>1</p>',
        '<p>More about phones.</p><div id="i1a"></div><p>Item 1A. Risk Factors</p><p>Supply risk.</p><p>2</p>',
    ]
)


def test_every_segment_has_one_page_and_one_section():
    document = build_document(FILING)
    assert [(s.page, s.section) for s in document.segments] == [
        (1, None),
        (1, "Item 1. Business"),
        (2, "Item 1. Business"),
        (2, "Item 1A. Risk Factors"),
    ]


def test_skips_unnumbered_front_matter_and_footers():
    text = build_document(FILING).markdown
    assert "Cover page" not in text
    assert "\n\n1\n" not in text and not text.endswith("2")


def test_markdown_has_page_markers_and_section_headings_in_order():
    text = build_document(FILING).markdown
    order = [
        text.index("<!-- page 1 -->"),
        text.index("## Item 1. Business"),
        text.index("<!-- page 2 -->"),
        text.index("## Item 1A. Risk Factors"),
    ]
    assert order == sorted(order)


def test_skips_a_numbered_table_of_contents_page():
    # Some filings (Google, NVIDIA, Microsoft) print a page number on the table of contents.
    filing = BREAK.join(
        [
            "<div>Cover page</div>",
            f"<div>{TOC}</div><p>1</p>",  # the table of contents, printed page 1
            '<div id="i1"></div><p>Item 1. Business</p><p>We make phones.</p><p>2</p>',
            '<div id="i1a"></div><p>Item 1A. Risk Factors</p><p>Supply risk.</p><p>3</p>',
        ]
    )
    document = build_document(filing)
    assert [s.page for s in document.segments] == [2, 3]
    assert "Risk Factors | 2" not in document.markdown
