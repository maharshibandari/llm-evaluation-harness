"""The provider contract.

The harness only ever calls ``complete``. Keeping the interface this small is
what makes the mock and the HTTP client interchangeable, and what lets a test
inject a provider that fails in exactly one way.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ..types import ChatRequest, Completion


@runtime_checkable
class Provider(Protocol):
    name: str
    model: str

    def complete(
        self, request: ChatRequest, timeout_s: float | None = None
    ) -> Completion:
        """Return a completion, or raise :class:`ProviderError`."""

    def describe(self) -> dict[str, Any]:
        """Facts about the provider recorded in ``results.json``."""
