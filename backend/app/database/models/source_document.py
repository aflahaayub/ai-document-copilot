import uuid
from datetime import date, datetime

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import Base


class SourceDocument(Base):
    """One SEC filing (e.g. Apple's 2024 10-K)."""

    __tablename__ = "source_documents"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    ticker: Mapped[str]
    cik: Mapped[str]
    form_type: Mapped[str]
    # SEC's unique ID for a filing; unique so the same filing can't be ingested twice.
    accession_number: Mapped[str] = mapped_column(unique=True)
    filing_date: Mapped[date]
    report_date: Mapped[date]
    source_url: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
