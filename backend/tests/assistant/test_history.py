from pydantic_ai.messages import ModelRequest, ModelResponse

from app.assistant.history import as_history
from app.database.models import ChatMessage


def test_saved_turns_become_model_messages_without_old_markers():
    history = as_history(
        [
            ChatMessage(role="user", content="AWS sales in 2023?"),
            ChatMessage(role="assistant", content="They grew 13% [S1][S2]."),
        ]
    )
    question, answer = history
    assert (
        isinstance(question, ModelRequest)
        and question.parts[0].content == "AWS sales in 2023?"
    )
    assert (
        isinstance(answer, ModelResponse)
        and answer.parts[0].content == "They grew 13%."
    )
