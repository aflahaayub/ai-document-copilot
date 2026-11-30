from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.config import settings


def database_url() -> URL:
    """DATABASE_URL from settings, pointed at the installed psycopg (v3) driver.

    DATABASE_URL is a plain postgresql:// URL, which SQLAlchemy would otherwise map to psycopg2.
    """
    return make_url(settings.database_url.get_secret_value()).set(
        drivername="postgresql+psycopg"
    )


def create_db_engine() -> AsyncEngine:
    """The app's engine and connection pool. Called once, at app startup."""
    return create_async_engine(database_url())


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Dependency: one session per request.

    Code after `yield` runs once the request is finished, so the session closes
    and its connection goes back to the pool.
    """
    # expire_on_commit=False: after commit(), objects keep their loaded values instead of
    # reloading them on next access, which in async mode would fail outside an `await`.
    async with AsyncSession(
        request.app.state.db_engine, expire_on_commit=False
    ) as session:
        yield session
