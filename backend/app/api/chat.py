from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.assistant.agent import AnswerDone, answer_stream, chat_model
from app.assistant.deps import deps_for
from app.assistant.history import HISTORY_TURNS, as_history
from app.auth.dependencies import CurrentUserDep
from app.chat.streaming import DONE, STREAM_HEADERS, sse
from app.database import chats
from app.database.session import DbSession
from app.retrieval.embeddings import OpenAIDep

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/threads", tags=["threads"])
chat_router = APIRouter(prefix="/chat", tags=["chat"])


class ApiModel(BaseModel):
    """Base for response bodies.

    - alias_generator: JSON keys are camelCase (`createdAt`), the TypeScript convention,
      while Python attributes stay snake_case (`created_at`).
    - validate_by_name: when building from an object, read `created_at`, not `createdAt`.
    - from_attributes: can be built straight from a SQLAlchemy object.
    """

    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, from_attributes=True
    )


class Thread(ApiModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class Message(ApiModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


@router.get("")
async def list_threads(user: CurrentUserDep, session: DbSession) -> list[Thread]:
    threads = await chats.list_threads(session, user.id)
    return [Thread.model_validate(thread) for thread in threads]


@router.get("/{thread_id}/messages")
async def list_messages(
    thread_id: UUID, user: CurrentUserDep, session: DbSession
) -> list[Message]:
    # 404 (not 403) for someone else's thread, so we don't reveal that it exists.
    if await chats.get_thread(session, user.id, thread_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thread not found")
    messages = await chats.list_messages(session, thread_id)
    return [Message.model_validate(message) for message in messages]


# --- POST /chat/stream ------------------------------------------------------------------
# The request body is what the AI SDK's useChat sends by default. Unknown extra fields are
# ignored (Pydantic's default), so newer SDK versions adding fields won't break this.


class MessagePart(BaseModel):
    type: str
    text: str | None = None  # only "text" parts have it


class UIMessage(BaseModel):
    id: str
    role: Literal["system", "user", "assistant"]
    parts: list[MessagePart]


class ChatRequest(BaseModel):
    # Only "submit-message" for now; "regenerate-message" is rejected with 422.
    trigger: Literal["submit-message"]
    # The chat id = our thread id. For a new chat the frontend makes it up
    # (crypto.randomUUID()); the thread is created when the first answer is saved.
    id: UUID
    messages: list[UIMessage] = Field(min_length=1)


# Any fixed id works: our answers have exactly one text block.
TEXT_PART_ID = "text-1"
# What the analyst sees if an answer fails midway (e.g. OpenAI is down). Nothing is saved.
ANSWER_FAILED = "The assistant couldn't finish this answer. Please try again."


@chat_router.post("/stream")
async def stream_chat(
    body: ChatRequest, user: CurrentUserDep, session: DbSession, openai: OpenAIDep
) -> StreamingResponse:
    # Every check happens before streaming starts, so failures are normal HTTP errors.
    # A thread id that doesn't exist yet is a new chat: save_turn creates it at the end.
    if await chats.belongs_to_someone_else(session, user.id, body.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thread not found")
    question = _question_text(body.messages[-1])
    # The conversation so far comes from OUR database, not from body.messages: the browser
    # can send anything, and only the server decides what the model sees.
    saved = await chats.recent_messages(session, body.id, HISTORY_TURNS)
    history = as_history(saved)
    # End the transaction now, so its database connection goes back to the pool while we
    # stream instead of being held for the whole answer.
    await session.commit()

    answer_id = uuid4()
    deps = deps_for(session, openai)
    model = chat_model(openai)

    async def events() -> AsyncGenerator[str, None]:
        yield sse({"type": "start", "messageId": str(answer_id)})
        yield sse({"type": "text-start", "id": TEXT_PART_ID})
        done: AnswerDone | None = None
        try:
            async for item in answer_stream(model, deps, question, history):
                if isinstance(item, AnswerDone):
                    done = item
                else:
                    yield sse({"type": "text-delta", "id": TEXT_PART_ID, "delta": item})
        except Exception:
            # The stream has started (status 200 is already sent), so the only way to tell
            # the browser is an error event. Details go to the log, not to the browser.
            # (A disconnect raises CancelledError, which isn't an Exception: not caught.)
            log.exception("answer_failed", thread_id=str(body.id))
            yield sse({"type": "error", "errorText": ANSWER_FAILED})
            return
        yield sse({"type": "text-end", "id": TEXT_PART_ID})

        assert done is not None  # answer_stream always ends with AnswerDone
        answer = done.answer
        if answer.unknown_labels:
            # Milestone 7's validator will reject these; for now, record them.
            log.warning("unknown_source_labels", labels=answer.unknown_labels)

        # Saved only once the whole answer exists. If the browser disconnects earlier, this
        # generator is cancelled before reaching here, so nothing is saved. Saving before
        # "finish" means a failed save ends the stream without "finish", which the page
        # treats as an error instead of a success.
        citations = [(c.label, c.chunk_id) for c in answer.citations]
        await chats.save_turn(
            session, user.id, body.id, question, answer.answer, answer_id, citations
        )
        await session.commit()
        log.info(
            "answer_saved",
            thread_id=str(body.id),
            searches=len(deps.searches),
            citations=len(citations),
            input_tokens=done.usage.input_tokens,
            output_tokens=done.usage.output_tokens,
        )

        yield sse({"type": "finish"})
        yield DONE

    return StreamingResponse(
        events(), media_type="text/event-stream", headers=STREAM_HEADERS
    )


def _question_text(message: UIMessage) -> str:
    """The text of the new question: the last message must be a user message with text."""
    text = "".join(part.text or "" for part in message.parts if part.type == "text")
    if message.role != "user" or not text.strip():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "The last message must be a user message with text",
        )
    return text.strip()
