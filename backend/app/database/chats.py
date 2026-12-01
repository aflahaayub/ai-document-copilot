from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import ChatMessage, ChatThread, MessageCitation

# Chosen: about one line in a sidebar.
TITLE_MAX_CHARS = 80


async def list_threads(session: AsyncSession, user_id: UUID) -> Sequence[ChatThread]:
    """The user's threads, most recently active first."""
    statement = (
        select(ChatThread)
        .where(ChatThread.user_id == user_id)
        .order_by(ChatThread.updated_at.desc())
    )
    return (await session.scalars(statement)).all()


async def get_thread(
    session: AsyncSession, user_id: UUID, thread_id: UUID
) -> ChatThread | None:
    """The thread, only if it belongs to this user. Someone else's thread looks missing."""
    statement = select(ChatThread).where(
        ChatThread.id == thread_id, ChatThread.user_id == user_id
    )
    return await session.scalar(statement)


async def belongs_to_someone_else(
    session: AsyncSession, user_id: UUID, thread_id: UUID
) -> bool:
    """True if a thread with this id exists and isn't this user's.

    A thread that doesn't exist yet is fine: it's a new chat, created on its first answer.
    """
    thread = await session.get(ChatThread, thread_id)
    return thread is not None and thread.user_id != user_id


async def list_messages(
    session: AsyncSession, thread_id: UUID
) -> Sequence[ChatMessage]:
    """A thread's messages, oldest first. Check ownership with get_thread before calling."""
    statement = (
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.created_at)
    )
    return (await session.scalars(statement)).all()


async def recent_messages(
    session: AsyncSession, thread_id: UUID, turns: int
) -> list[ChatMessage]:
    """The thread's last `turns` question/answer pairs, oldest first.

    Messages are always saved in pairs (save_turn), so the last 2 × turns rows are whole
    pairs. Check ownership before calling.
    """
    statement = (
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(2 * turns)
    )
    return list(reversed((await session.scalars(statement)).all()))


async def save_turn(
    session: AsyncSession,
    user_id: UUID,
    thread_id: UUID,
    question: str,
    answer: str,
    answer_id: UUID,
    citations: Sequence[tuple[str, UUID]] = (),
) -> None:
    """Save one question + answer, and the chunks the answer cites as (label, chunk id).

    On a thread's first question, this creates the thread. The caller commits.
    """
    # Create the thread if it doesn't exist yet, titled with this first question.
    # ON CONFLICT DO NOTHING: an existing thread keeps its title.
    # split()/join() turns newlines and repeated spaces into single spaces.
    title = " ".join(question.split())[:TITLE_MAX_CHARS]
    await session.execute(
        insert(ChatThread)
        .values(id=thread_id, user_id=user_id, title=title)
        .on_conflict_do_nothing(index_elements=[ChatThread.id])
    )
    thread = await get_thread(session, user_id, thread_id)
    if thread is None:
        # The id is someone else's thread. The route checks this before streaming, so only
        # a thread created by another user during this stream could get here. Never write
        # into it; failing here ends the stream without "finish".
        raise PermissionError("Thread belongs to another user")

    session.add(ChatMessage(thread_id=thread_id, role="user", content=question))
    # Two separate INSERTs on purpose: created_at is clock_timestamp(), and two rows inserted
    # by one statement could get the same timestamp and lose their order.
    await session.flush()
    session.add(
        ChatMessage(id=answer_id, thread_id=thread_id, role="assistant", content=answer)
    )
    await session.flush()  # the answer row must exist before citations point to it
    session.add_all(
        MessageCitation(message_id=answer_id, chunk_id=chunk_id, label=label)
        for label, chunk_id in citations
    )
    thread.updated_at = datetime.now(UTC)
    await session.flush()
