"""A fake assistant: always the same answer, sent word by word. The real agent replaces this."""

import asyncio
import re
from collections.abc import AsyncGenerator

STUB_ANSWER = (
    "This is a placeholder answer from the stub assistant. Once the real assistant is "
    "connected, it will answer questions about the 10-K filings and cite the filing and "
    "page for every claim."
)

# Chosen, not measured: slow enough to see the words arrive, fast enough not to be annoying.
WORD_DELAY_SECONDS = 0.05


async def stub_answer() -> AsyncGenerator[str, None]:
    """Yield the answer in pieces: each word with its trailing space."""
    for piece in re.findall(r"\S+\s*", STUB_ANSWER):
        await asyncio.sleep(WORD_DELAY_SECONDS)
        yield piece
