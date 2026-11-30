from fastapi import Request
from supabase import AsyncClient, AsyncClientOptions, acreate_client

from app.config import settings


async def create_supabase_client() -> AsyncClient:
    """Create the Supabase client, using the anon (public) key. Called once, at app startup."""
    return await acreate_client(
        settings.supabase_url,
        settings.supabase_anon_key,
        # The backend never signs in as a user, so this client holds no session
        # to save or refresh. Each request's token is passed in explicitly.
        options=AsyncClientOptions(auto_refresh_token=False, persist_session=False),
    )


def get_supabase(request: Request) -> AsyncClient:
    """Dependency: the shared client that main.py's lifespan stored on app.state."""
    return request.app.state.supabase
