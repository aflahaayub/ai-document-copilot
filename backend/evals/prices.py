"""OpenAI prices in dollars per 1M tokens, Standard tier, from OpenAI's pricing page
(https://developers.openai.com/api/docs/pricing, checked 2026-11-30). Cached input = the start
of a prompt OpenAI has seen recently, billed at a lower rate."""

from pydantic_ai.usage import RunUsage

PRICES = {
    "gpt-6-luna": {"input": 0.10, "cached_input": 0.01, "output": 0.50},
    "gpt-6.2-sol": {"input": 2.00, "cached_input": 0.10, "output": 10.00},
}


def cost(model: str, usage: RunUsage) -> float:
    """Dollars for one run's model calls (the query embeddings are extra: ≈ $0.000002 each)."""
    price = PRICES[model]
    fresh_input = usage.input_tokens - usage.cache_read_tokens
    return (
        fresh_input * price["input"]
        + usage.cache_read_tokens * price["cached_input"]
        + usage.output_tokens * price["output"]
    ) / 1_000_000
