"""llm-evaluation-harness: run, score, report and compare LLM evaluations.

The package is standard library only. The public surface is small on purpose:

    from evalharness import load_dataset, Runner, RunConfig, build_metrics
"""

from ._version import __version__
from .dataset import DatasetError, load_dataset
from .metrics import METRIC_REGISTRY, build_metrics
from .providers.base import Provider
from .providers.mock import MockProvider
from .providers.openai_compat import OpenAICompatibleProvider
from .runner import Runner, RunConfig
from .types import (
    Attempt,
    Case,
    CaseResult,
    ChatRequest,
    Completion,
    Message,
    ProviderError,
    RubricCheck,
    Usage,
)

__all__ = [
    "Attempt",
    "Case",
    "CaseResult",
    "ChatRequest",
    "Completion",
    "DatasetError",
    "METRIC_REGISTRY",
    "Message",
    "MockProvider",
    "OpenAICompatibleProvider",
    "Provider",
    "ProviderError",
    "RubricCheck",
    "RunConfig",
    "Runner",
    "Usage",
    "build_metrics",
    "load_dataset",
    "__version__",
]
