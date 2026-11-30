"""Check every test question's answer against the ORIGINAL filing (not our database).

For each question: the evidence phrase must appear on exactly the expected printed pages of the
downloaded .htm, using the same page splitting as ingestion. From backend/:
    uv run --group ingest python -m evals.check_questions
"""

import json
from pathlib import Path

from ingest.manifest import read_manifest
from ingest.markdown import remove_xbrl_header
from ingest.pages import split_pages, visible_text

QUESTIONS = Path(__file__).with_name("search_questions.json")


def normalize(text: str) -> str:
    """Straight quotes and single spaces, so typography doesn't decide a match.

    Numbers tagged for XBRL sit in their own HTML element, which leaves a space in the text:
    "$ 90.2 billion", "$( 12.7 )". Those spaces are removed too.
    """
    for curly, straight in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"')):
        text = text.replace(curly, straight)
    text = " ".join(text.split())
    return text.replace("$ ", "$").replace("( ", "(").replace(" )", ")")


def main() -> None:
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    filings = {(f.ticker, f.report_date.year): f for f in read_manifest()}
    failures = 0
    for q in questions:
        filing = filings[(q["tickers"][0], q["fiscal_years"][0])]
        html = remove_xbrl_header(filing.path.read_text(encoding="utf-8"))
        evidence = normalize(q["evidence"])
        found = sorted(
            page.number
            for page in split_pages(html)
            if page.number is not None
            and evidence in normalize(visible_text(html[page.start : page.end]))
        )
        ok = found == sorted(q["expected_pages"])
        failures += not ok
        print(
            f"{'ok  ' if ok else 'FAIL'} {q['id']:24} expected {q['expected_pages']}, found {found}"
        )
    print(f"{len(questions) - failures} of {len(questions)} questions check out.")


if __name__ == "__main__":
    main()
