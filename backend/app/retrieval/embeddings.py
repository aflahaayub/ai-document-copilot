"""Turn a question into the same kind of numbers the chunks have (step 16), for vector search."""

from typing import Annotated

from fastapi import Depends, Request
from openai import AsyncOpenAI

from app.config import settings
from app.database.models import EMBEDDING_DIMENSIONS


def create_openai_client() -> AsyncOpenAI:
    """The app's OpenAI client. Called once, at app startup."""
    return AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())


def get_openai(request: Request) -> AsyncOpenAI:
    """Dependency: the shared client that main.py's lifespan stored on app.state."""
    return request.app.state.openai


# Shorthand for route parameters: `openai: OpenAIDep`.
OpenAIDep = Annotated[AsyncOpenAI, Depends(get_openai)]


async def embed_question(client: AsyncOpenAI, question: str) -> list[float]:
    """1,536 numbers for the question, from the SAME model as the chunks.

    A different model would put the numbers on a different "map", and distances between the
    question and the chunks would mean nothing.
    """
    response = await client.embeddings.create(
        input=question,
        model=settings.openai_embedding_model,
        dimensions=EMBEDDING_DIMENSIONS,
    )
    embedding = response.data[0].embedding
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"OpenAI returned {len(embedding)} numbers, expected {EMBEDDING_DIMENSIONS}"
        )
    return embedding
