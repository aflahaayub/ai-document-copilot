"""The AI SDK's "UI message stream" format, sent as Server-Sent Events (SSE).

Each event is one line `data: <json>` followed by a blank line. The format matches what
pydantic-ai's Vercel AI adapter produces (pydantic_ai/ui/vercel_ai/), so the frontend won't
notice if we switch to that adapter later. Docs: https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol
"""

import json

# The same headers the AI SDK's own server helpers send (UI_MESSAGE_STREAM_HEADERS in `ai`).
STREAM_HEADERS = {
    # Which stream format (and version) this response uses.
    "x-vercel-ai-ui-message-stream": "v1",
    # Don't store the stream in any cache.
    "cache-control": "no-cache",
    # Ask proxies (e.g. nginx-style ones in front of the backend) not to buffer the stream,
    # which would hold the pieces back and deliver the whole answer at once.
    "x-accel-buffering": "no",
}

# The last event of every stream.
DONE = "data: [DONE]\n\n"


def sse(event: dict[str, str]) -> str:
    """One event as SSE text, e.g. {"type": "finish"} -> 'data: {"type":"finish"}\\n\\n'."""
    return f"data: {json.dumps(event, separators=(',', ':'))}\n\n"
