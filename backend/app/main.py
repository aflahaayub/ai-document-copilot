from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat
from app.auth.dependencies import CurrentUser, CurrentUserDep
from app.config import settings
from app.database.session import create_db_engine
from app.database.supabase import create_supabase_client
from app.retrieval.embeddings import create_openai_client


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Code before `yield` runs once at startup, before the first request is served.
    app.state.supabase = await create_supabase_client()
    app.state.db_engine = create_db_engine()
    app.state.openai = create_openai_client()
    yield
    # Code after `yield` runs once at shutdown: close the pooled connections.
    await app.state.db_engine.dispose()
    await app.state.openai.close()


app = FastAPI(title="Document Copilot API", lifespan=lifespan)

# The browser blocks the frontend (another origin) from calling this API unless we allow it here.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(chat.router)
app.include_router(chat.chat_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/me")
async def me(user: CurrentUserDep) -> CurrentUser:
    """The signed-in user. Without a valid token, get_current_user stops the request with 401."""
    return user


if __name__ == "__main__":
    uvicorn.run("app.main:app", reload=True)
