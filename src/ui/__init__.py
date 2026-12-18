"""Paket antarmuka web Gradio untuk Del-MaintOps Copilot (Milestone 5)."""

from ui.layout import OFFICIAL_EXAMPLES, build_demo
from ui.mock_client import MockGenAIClient
from ui.runtime import AppRuntime

__all__ = [
    "AppRuntime",
    "MockGenAIClient",
    "OFFICIAL_EXAMPLES",
    "build_demo",
]
