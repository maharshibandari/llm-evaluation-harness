"""Token pricing and cost accounting.

Prices here are *simulated inputs*, not a live price list. The mock models do
not exist, and the numbers attached to them are arbitrary but fixed so that a
run is reproducible. For a real provider pass ``--price-in`` / ``--price-out``
(USD per 1M tokens) on the command line, or edit :data:`PRICES`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .types import Usage


@dataclass(frozen=True)
class Price:
    """USD per 1,000,000 tokens."""

    input_per_mtok: float
    output_per_mtok: float

    def cost(self, usage: Usage) -> float:
        return (
            usage.prompt_tokens * self.input_per_mtok
            + usage.completion_tokens * self.output_per_mtok
        ) / 1_000_000.0


#: Simulated price list. Mock models only: see the module docstring.
PRICES: Mapping[str, Price] = {
    "mock-gpt-small": Price(0.15, 0.60),
    "mock-gpt-large": Price(2.50, 10.00),
    "mock-gpt-degraded": Price(0.15, 0.60),
}


class UnknownModelError(KeyError):
    """Raised when a run asks for a model with no known price."""


def price_for(model: str) -> Price:
    try:
        return PRICES[model]
    except KeyError as exc:
        known = ", ".join(sorted(PRICES))
        raise UnknownModelError(
            f"no price for model {model!r}; known models: {known}. "
            "Pass --price-in/--price-out to price an unlisted model."
        ) from exc


def resolve_price(
    model: str,
    price_in: float | None = None,
    price_out: float | None = None,
) -> Price:
    """CLI override wins; otherwise look the model up."""

    if price_in is not None and price_out is not None:
        return Price(price_in, price_out)
    return price_for(model)


def cost_of(price: Price, usage: Usage) -> float:
    return price.cost(usage)
