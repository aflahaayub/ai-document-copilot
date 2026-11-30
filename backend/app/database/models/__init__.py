# Every model must be imported here: Alembic only sees tables registered on Base.metadata,
# and a model is registered when its module is imported.
from app.database.models.base import Base
from app.database.models.chat_message import ChatMessage
from app.database.models.chat_thread import ChatThread
from app.database.models.document_chunk import EMBEDDING_DIMENSIONS, DocumentChunk
from app.database.models.message_citation import MessageCitation
from app.database.models.source_document import SourceDocument
from app.database.models.user_profile import UserProfile

__all__ = [
    "EMBEDDING_DIMENSIONS",
    "Base",
    "ChatMessage",
    "ChatThread",
    "DocumentChunk",
    "MessageCitation",
    "SourceDocument",
    "UserProfile",
]
