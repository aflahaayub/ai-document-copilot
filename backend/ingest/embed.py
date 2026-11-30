"""Texts -> OpenAI embeddings, in batches, checked before anything is written."""

from collections.abc import Sequence
from dataclasses import dataclass

from openai import OpenAI

# Decided in step 13: at most 100 × 800 = 80,000 tokens per request (the API allows 300,000).
BATCH_SIZE = 100


@dataclass(frozen=True)
class Embeddings:
    vectors: list[list[float]]  # one per text, in the same order
    tokens: int  # as OpenAI reports (and bills) them


def embed_texts(
    client: OpenAI,
    texts: Sequence[str],
    model: str,
    dimensions: int,
    batch_size: int = BATCH_SIZE,
) -> Embeddings:
    vectors: list[list[float]] = []
    tokens = 0
    for start in range(0, len(texts), batch_size):
        batch = list(texts[start : start + batch_size])
        response = client.embeddings.create(
            input=batch, model=model, dimensions=dimensions
        )
        # Match by the `index` OpenAI gives each embedding (the input it belongs to), not by
        # position: the API documents the index, not the order.
        by_index = {item.index: item.embedding for item in response.data}
        if sorted(by_index) != list(range(len(batch))):
            raise ValueError(
                f"OpenAI returned {len(response.data)} embeddings for {len(batch)} texts"
            )
        for index in range(len(batch)):
            if len(by_index[index]) != dimensions:
                raise ValueError(
                    f"OpenAI returned an embedding of {len(by_index[index])} numbers, "
                    f"expected {dimensions}"
                )
            vectors.append(by_index[index])
        tokens += response.usage.total_tokens
    return Embeddings(vectors=vectors, tokens=tokens)
