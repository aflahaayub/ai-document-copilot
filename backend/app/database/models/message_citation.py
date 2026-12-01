import uuid

from sqlalchemy import ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import Base


class MessageCitation(Base):
    """Links an assistant message to a chunk it cited."""

    __tablename__ = "message_citations"
    __table_args__ = (UniqueConstraint("message_id", "chunk_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE")
    )
    # No cascade: deleting a cited chunk must fail loudly rather than silently strip old answers of their sources.
    chunk_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_chunks.id"))
    # The marker in the answer's text ("S3" for "[S3]"), so a saved answer's markers can be
    # matched to their chunks, e.g. to show sources after a refresh (Milestone 7).
    label: Mapped[str]
