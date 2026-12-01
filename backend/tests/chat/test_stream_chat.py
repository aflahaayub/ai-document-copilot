"""POST /chat/stream with the agent, but no OpenAI and no database: a fake model, a fake
search and fake saving. Checks the contract with the browser: the event sequence, what is
saved, and what happens when the answer fails midway."""

import json
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from app.api import chat as chat_route
from app.assistant.deps import DocumentAgentDeps
from app.auth.dependencies import CurrentUser, get_current_user
from app.database.models import ChatMessage
from app.database.session import get_db_session
from app.main import app
from app.retrieval.embeddings import get_openai
from app.retrieval.retriever import Passage

USER = CurrentUser(id=uuid4(), email="analyst@example.com")
CHUNK = uuid4()


class FakeSession:
    async def commit(self) -> None:
        pass


def passage() -> Passage:
    return Passage(
        chunk_id=CHUNK,
        ticker="AMZN",
        company="Amazon.com, Inc.",
        fiscal_year=2023,
        form_type="10-K",
        section="Item 7",
        page_start=25,
        page_end=25,
        source_url="https://www.sec.gov/x",
        content="header\n\nAWS sales increased 13% in 2023.",
        vector_rank=1,
        keyword_rank=1,
        rrf_score=0.03,
    )


@pytest.fixture
def saved(monkeypatch) -> list[dict]:
    """Replaces the database calls; returns what save_turn was asked to save."""
    calls: list[dict] = []

    async def not_someone_elses(session, user_id, thread_id):
        return False

    async def earlier_turn(session, thread_id, turns):
        return [
            ChatMessage(role="user", content="What were Amazon's sales in 2023?"),
            ChatMessage(role="assistant", content="They grew 12% [S1]."),
        ]

    async def save_turn(
        session, user_id, thread_id, question, answer, answer_id, citations
    ):
        calls.append({"question": question, "answer": answer, "citations": citations})

    monkeypatch.setattr(chat_route.chats, "belongs_to_someone_else", not_someone_elses)
    monkeypatch.setattr(chat_route.chats, "recent_messages", earlier_turn)
    monkeypatch.setattr(chat_route.chats, "save_turn", save_turn)

    async def fake_search(query, filters):
        return [passage()]

    monkeypatch.setattr(
        chat_route,
        "deps_for",
        lambda session, openai: DocumentAgentDeps(search=fake_search),
    )
    app.dependency_overrides = {
        get_current_user: lambda: USER,
        get_db_session: lambda: FakeSession(),
        get_openai: lambda: None,
    }
    yield calls
    app.dependency_overrides = {}


def use_model(monkeypatch, stream_function) -> None:
    model = FunctionModel(stream_function=stream_function)
    monkeypatch.setattr(chat_route, "chat_model", lambda openai: model)


def post(question: str) -> list[dict | str]:
    body = {
        "trigger": "submit-message",
        "id": str(uuid4()),
        "messages": [
            {"id": "m1", "role": "user", "parts": [{"type": "text", "text": question}]}
        ],
    }
    # No `with`: the app's startup (real Supabase, database, OpenAI clients) isn't needed.
    response = TestClient(app).post("/chat/stream", json=body)
    assert response.status_code == 200
    events = [
        line.removeprefix("data: ") for line in response.text.split("\n\n") if line
    ]
    return [event if event == "[DONE]" else json.loads(event) for event in events]


def test_streams_the_agents_answer_and_saves_it_with_its_citations(saved, monkeypatch):
    seen_history: list[str] = []

    async def model(messages, info):
        if not any(
            isinstance(p, ToolReturnPart)
            for m in messages
            if isinstance(m, ModelRequest)
            for p in m.parts
        ):
            seen_history.extend(
                p.content
                for m in messages
                if isinstance(m, ModelRequest)
                for p in m.parts
                if isinstance(p, UserPromptPart)
            )
            yield {
                0: DeltaToolCall(
                    "search_filings", '{"query": "AWS sales"}', tool_call_id="c1"
                )
            }
        else:
            yield "AWS sales grew 13% "
            yield "[S1]."

    use_model(monkeypatch, model)
    events = post("And AWS?")

    types = [e if isinstance(e, str) else e["type"] for e in events]
    assert types == [
        "start",
        "text-start",
        "text-delta",
        "text-delta",
        "text-end",
        "finish",
        "[DONE]",
    ]
    assert (
        "".join(
            e["delta"]
            for e in events
            if isinstance(e, dict) and e["type"] == "text-delta"
        )
        == "AWS sales grew 13% [S1]."
    )
    # The model saw the earlier question (from the database) before the new one.
    assert seen_history == ["What were Amazon's sales in 2023?", "And AWS?"]
    assert saved == [
        {
            "question": "And AWS?",
            "answer": "AWS sales grew 13% [S1].",
            "citations": [("S1", CHUNK)],
        }
    ]


def test_a_failure_midway_sends_an_error_event_and_saves_nothing(saved, monkeypatch):
    async def model(messages, info):
        yield "Partial answer"
        raise RuntimeError("OpenAI is down")

    use_model(monkeypatch, model)
    events = post("How did AWS sales change?")

    assert events[-1] == {"type": "error", "errorText": chat_route.ANSWER_FAILED}
    assert "finish" not in [e["type"] for e in events if isinstance(e, dict)]
    assert saved == []


def test_someone_elses_thread_is_404_before_any_model_call(saved, monkeypatch):
    async def someone_elses(session, user_id, thread_id: UUID):
        return True

    monkeypatch.setattr(chat_route.chats, "belongs_to_someone_else", someone_elses)

    async def model(messages, info):
        raise AssertionError("the model must not be called")
        yield ""

    use_model(monkeypatch, model)
    body = {
        "trigger": "submit-message",
        "id": str(uuid4()),
        "messages": [
            {"id": "m1", "role": "user", "parts": [{"type": "text", "text": "q"}]}
        ],
    }
    assert TestClient(app).post("/chat/stream", json=body).status_code == 404
