from ingest.markdown import (
    remove_page_footer,
    remove_page_header,
    remove_xbrl_header,
    to_markdown,
)


def test_collapses_empty_table_cells_and_drops_empty_rows():
    html = (
        "<table><tr><td></td><td></td></tr>"
        "<tr><td>Net sales</td><td></td><td></td><td>391,035</td></tr></table>"
    )
    assert to_markdown(html) == "| Net sales | 391,035 |"


def test_removes_the_xbrl_header_even_with_a_nested_div():
    html = '<div style="display:none"><ix:header><div>machine data</div>more</ix:header></div><p>Text</p>'
    assert to_markdown(remove_xbrl_header(html)) == "Text"


def test_removes_each_footer_style():
    assert remove_page_footer("Some text.\n\n23", 23) == "Some text."
    assert remove_page_footer("Some text.\n\n23.", 23) == "Some text."
    assert (
        remove_page_footer("Some text.\n\nApple Inc. | 2024 Form 10-K | 23", 23)
        == "Some text."
    )


def test_keeps_text_that_only_looks_like_a_footer():
    # A different number, or a long line that happens to end in the page number, stays.
    assert remove_page_footer("Some text.\n\n24", 23) == "Some text.\n\n24"
    sentence = "Revenue grew in every one of the regions we operate in during fiscal 2024 to 23"
    assert remove_page_footer(sentence, 23) == sentence


def test_keeps_link_text_but_drops_internal_link_targets():
    html = '<p>See <a href="#i3f9">Note 5</a> for details.</p>'
    assert to_markdown(html) == "See Note 5 for details."


def test_removes_navigation_and_running_headers_at_the_top_of_a_page():
    assert remove_page_header("Table of Contents\n\nGuidance text.") == "Guidance text."
    assert (
        remove_page_header("| Table of Contents | Alphabet Inc. |\nRisk text.")
        == "Risk text."
    )
    assert (
        remove_page_header("PART II\nItem 7\nIndustry Trends\nText.")
        == "Industry Trends\nText."
    )


def test_keeps_real_headings_and_text_lower_on_the_page():
    heading = "ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS\nText."
    assert remove_page_header(heading) == heading
    # "PART II" lower down (not at the top) is content, not a running header.
    assert remove_page_header("Intro text.\nPART II") == "Intro text.\nPART II"
