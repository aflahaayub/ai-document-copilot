from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import UserProfile


async def ensure_user_profile(session: AsyncSession, user_id: UUID, email: str) -> None:
    """Create the user's profile row if it doesn't exist yet. The caller commits.

    INSERT ... ON CONFLICT (id) DO NOTHING: one statement, safe to run on every request.
    """
    statement = (
        insert(UserProfile)
        .values(id=user_id, email=email)
        .on_conflict_do_nothing(index_elements=[UserProfile.id])
    )
    await session.execute(statement)
