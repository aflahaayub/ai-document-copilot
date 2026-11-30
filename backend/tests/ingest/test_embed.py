"""Embedding tests with a fake OpenAI client: no network, no cost."""

from types import SimpleNamespace

import pytest

from ingest.embed import embed_texts


class FakeClient:
    """Stands in for openai.OpenAI. Each "embedding" encodes its text, so order is checkable."""

    def __init__(self, shuffle: bool = False, drop: int = 0, dimensions: int = 3):
        self.requests: list[list[str]] = []
        self.embeddings = SimpleNamespace(create=self.create)
        self.shuffle, self.drop, self.dimensions = shuffle, drop, dimensions

    def create(self, *, input, model, dimensions):
        self.requests.append(input)
        data = [
            SimpleNamespace(index=i, embedding=[float(text)] * self.dimensions)
            for i, text in enumerate(input)
        ]
        if self.shuffle:
            data.reverse()
        data = data[self.drop :]
        return SimpleNamespace(
            data=data, usage=SimpleNamespace(total_tokens=len(input))
        )


def texts(count: int) -> list[str]:
    return [str(n) for n in range(count)]


def test_sends_batches_of_100_in_order():
    client = FakeClient()
    result = embed_texts(client, texts(250), "model", 3)
    assert [len(request) for request in client.requests] == [100, 100, 50]
    assert client.requests[2][0] == "200"
    assert result.tokens == 250


def test_matches_each_embedding_to_its_text_by_index():
    result = embed_texts(FakeClient(shuffle=True), texts(5), "model", 3)
    assert [vector[0] for vector in result.vectors] == [0.0, 1.0, 2.0, 3.0, 4.0]


def test_fails_when_an_embedding_is_missing():
    with pytest.raises(ValueError, match="4 embeddings for 5 texts"):
        embed_texts(FakeClient(drop=1), texts(5), "model", 3)


def test_fails_when_an_embedding_has_the_wrong_size():
    with pytest.raises(ValueError, match="2 numbers, expected 3"):
        embed_texts(FakeClient(dimensions=2), texts(5), "model", 3)
