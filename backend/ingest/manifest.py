"""Read data/downloads/manifest.json (written by data/download.py)."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

# backend/ingest/manifest.py -> repo root -> data/downloads
DOWNLOADS_DIR = Path(__file__).resolve().parents[2] / "data" / "downloads"


@dataclass(frozen=True)
class Filing:
    ticker: str
    cik: str
    form_type: str
    filing_date: date
    report_date: date
    accession_number: str
    source_url: str
    path: Path


def read_manifest(downloads_dir: Path = DOWNLOADS_DIR) -> list[Filing]:
    data = json.loads((downloads_dir / "manifest.json").read_text(encoding="utf-8"))
    return [
        Filing(
            ticker=entry["ticker"],
            cik=entry["cik"],
            form_type=entry["form"],
            filing_date=date.fromisoformat(entry["filing_date"]),
            report_date=date.fromisoformat(entry["report_date"]),
            accession_number=entry["accession_number"],
            source_url=entry["source_url"],
            # local_path uses Windows separators ("2024\\aapl_….htm"); normalize them.
            path=downloads_dir / Path(entry["local_path"].replace("\\", "/")),
        )
        for entry in data["filings"]
    ]
