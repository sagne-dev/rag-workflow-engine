"""What AI models cost. Checked against the providers' price lists on 2026-12-23.

Costs are whole billionths of a dollar ("nano"), because one short search costs less than
a millionth. They are estimates and lean high: discounts for repeated input are ignored.
Some models charge more for prompts above 100,000 tokens. Ours stay far below that.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

NANO_PER_USD = 1_000_000_000


@dataclass(frozen=True, slots=True)
class Price:
    """Billionths of a dollar per token, which equals dollars per billion tokens."""

    input: int
    output: int = 0

    def cost(self, input_tokens: int, output_tokens: int) -> int:
        return input_tokens * self.input + output_tokens * self.output


_FREE = Price(0)
_PRICES: Mapping[tuple[str, str], Price] = {
    ("openai", "text-embedding-3-small"): Price(20),
    ("openai", "gpt-6.1-terra"): Price(1_000, 5_000),
    ("anthropic", "claude-fable-5-2"): Price(8_000, 40_000),
    ("anthropic", "claude-opus-5-6"): Price(4_000, 20_000),
    ("anthropic", "claude-opus-5-5"): Price(4_000, 20_000),
    ("anthropic", "claude-opus-5"): Price(5_000, 25_000),
    ("anthropic", "claude-sonnet-5-6"): Price(2_000, 10_000),
    ("anthropic", "claude-sonnet-5-5"): Price(2_000, 10_000),
    ("anthropic", "claude-sonnet-5"): Price(2_000, 10_000),
    ("anthropic", "claude-haiku-5-5"): Price(100, 500),
    ("anthropic", "claude-haiku-4-5"): Price(1_000, 5_000),
}


def price_of(provider: str, model: str) -> Price | None:
    """The price, or `None` if this model is not on the list."""
    # Only Gemini's free plan is supported.
    return _FREE if provider in ("fake", "gemini") else _PRICES.get((provider, model))


def to_nano(usd: Decimal) -> int:
    return int(usd * NANO_PER_USD)


def to_usd(nano: int) -> float:
    """For display only."""
    return nano / NANO_PER_USD
