"""What the agent's tool needs while answering one question, and the S# labels it hands out."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from uuid import UUID

from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.retrieval.queries import Filters
from app.retrieval.retriever import Passage, search

# How the tool searches: the real `search` in the app, a fake one in unit tests.
SearchFn = Callable[[str, Filters], Awaitable[list[Passage]]]


class SourceRegistry:
    """Gives every passage the model sees a label (S1, S2, …) that means that one passage
    for the whole answer, and remembers it.

    Labels keep counting across searches. A passage found twice keeps its first label.
    Only labels in here were really retrieved for this question: Milestone 7's validator
    checks citations against this list.
    """

    def __init__(self) -> None:
        self._by_label: dict[str, Passage] = {}
        self._label_of: dict[UUID, str] = {}

    def add(self, passage: Passage) -> str:
        if passage.chunk_id not in self._label_of:
            label = f"S{len(self._by_label) + 1}"
            self._by_label[label] = passage
            self._label_of[passage.chunk_id] = label
        return self._label_of[passage.chunk_id]

    def get(self, label: str) -> Passage | None:
        return self._by_label.get(label)

    def __len__(self) -> int:
        return len(self._by_label)


@dataclass(frozen=True)
class SearchLog:
    """One search the agent ran: what it asked for and which labels came back."""

    query: str
    filters: Filters
    labels: list[str]


@dataclass
class DocumentAgentDeps:
    search: SearchFn
    sources: SourceRegistry = field(default_factory=SourceRegistry)
    searches: list[SearchLog] = field(default_factory=list)


def deps_for(session: AsyncSession, openai: AsyncOpenAI) -> DocumentAgentDeps:
    """Deps for one question, searching our database with our OpenAI client."""

    async def run_search(query: str, filters: Filters) -> list[Passage]:
        passages = await search(session, openai, query, filters)
        # End the (read-only) transaction, so the connection goes back to the pool while
        # the model reads the passages for several seconds, instead of being held.
        await session.commit()
        return passages

    return DocumentAgentDeps(search=run_search)
