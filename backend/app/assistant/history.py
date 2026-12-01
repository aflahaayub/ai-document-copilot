"""Earlier turns of a thread, as the agent's conversation history (step 23, decision 7)."""

from collections.abc import Sequence

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)

from app.assistant.outputs import strip_markers
from app.database.models import ChatMessage

# Chosen: enough for a chain of follow-ups ("and in 2023?", "and the year before?"), and it
# caps how much old text every new question re-sends.
HISTORY_TURNS = 5


def as_history(messages: Sequence[ChatMessage]) -> list[ModelMessage]:
    """Saved messages (from OUR database, not the browser) -> PydanticAI messages.

    Old answers lose their [S#] markers: those labels pointed at the passages of that
    answer, and in a new answer only passages from new searches can be cited.
    """
    history: list[ModelMessage] = []
    for message in messages:
        if message.role == "user":
            history.append(
                ModelRequest(parts=[UserPromptPart(content=message.content)])
            )
        else:
            text = strip_markers(message.content)
            history.append(ModelResponse(parts=[TextPart(content=text)]))
    return history
