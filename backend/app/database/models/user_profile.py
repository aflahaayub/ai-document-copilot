import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Table, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import Base

# Supabase Auth's own user table. Declared only so `user_profiles.id` can reference it;
# alembic/env.py tells Alembic never to create or drop anything in the `auth` schema.
auth_users = Table(
    "users", Base.metadata, Column("id", Uuid, primary_key=True), schema="auth"
)


class UserProfile(Base):
    """The app's record of one signed-in user, keyed by their Supabase Auth ID."""

    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("auth.users.id", ondelete="CASCADE"), primary_key=True
    )
    email: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
