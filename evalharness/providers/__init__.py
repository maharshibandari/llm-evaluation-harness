"""Provider implementations.

A provider is anything with ``name``, ``model`` and
``complete(request, timeout_s=None) -> Completion``. Two ship here: an offline
mock for reproducible runs, and a small OpenAI-compatible HTTP client.
"""

from .base import Provider
from .mock import MockProvider, MockScriptError, load_mock_script
from .openai_compat import OpenAICompatibleProvider, classify_status

__all__ = [
    "MockProvider",
    "MockScriptError",
    "OpenAICompatibleProvider",
    "Provider",
    "classify_status",
    "load_mock_script",
]
