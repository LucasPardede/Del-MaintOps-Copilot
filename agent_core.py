"""Compatibility entry point for the canonical agent in ``src.agent_core``."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from src.agent_core import (  # noqa: E402
    DEFAULT_MAX_ITERATIONS,
    DEFAULT_MODEL,
    AgentResult,
    DelMaintOpsAgent,
    ThoughtStep,
    main,
    wrap_user_input,
)

__all__ = [
    "DEFAULT_MAX_ITERATIONS",
    "DEFAULT_MODEL",
    "AgentResult",
    "DelMaintOpsAgent",
    "ThoughtStep",
    "main",
    "wrap_user_input",
]

if __name__ == "__main__":
    main()
