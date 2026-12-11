"""
Del-MaintOps Copilot - Root Entry Point (agent_core.py)
-------------------------------------------------------
Pintu masuk modul ReAct Agent langsung dari root repositori:
    uv run python agent_core.py --query "Cek status TK-020 dan langkah K3 penanganannya"
    uv run python agent_core.py --interactive
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agent.agent_core import (  # noqa: E402
    DEFAULT_GEMINI_MODEL,
    AgentTurnResult,
    DelMaintOpsReActAgent,
    GoogleGenAILLMClient,
    InProcessFastMCPBackend,
    MissingAPIKeyError,
    ReActStep,
    StdioMCPBackend,
)

__all__ = [
    "AgentTurnResult",
    "DEFAULT_GEMINI_MODEL",
    "DelMaintOpsReActAgent",
    "GoogleGenAILLMClient",
    "InProcessFastMCPBackend",
    "MissingAPIKeyError",
    "ReActStep",
    "StdioMCPBackend",
    "main",
]


def main(argv: Optional[Sequence[str]] = None) -> None:
    """Entry point CLI cepat untuk menguji ReAct Agent."""
    parser = argparse.ArgumentParser(
        description="Del-MaintOps Copilot - ReAct Agent (Gemini 2.5 Flash + ChromaDB RAG + FastMCP)"
    )
    parser.add_argument("--query", "-q", type=str, help="Satu kueri yang akan diproses agen.")
    parser.add_argument("--model", type=str, default=None, help=f"Model Gemini (default: {DEFAULT_GEMINI_MODEL}).")
    parser.add_argument("--trace", action="store_true", help="Tampilkan jejak Thought-Action-Observation.")
    parser.add_argument("--interactive", "-i", action="store_true", help="Mode percakapan interaktif.")
    args = parser.parse_args(argv)

    try:
        agent = DelMaintOpsReActAgent(model=args.model)
        if args.query:
            res = agent.run(args.query)
            if args.trace:
                print(res.format_thought_trace())
            else:
                print(res.final_answer)
            return

        print("=" * 72)
        print(f"  Del-MaintOps Copilot ReAct Agent (Model: {agent.model})")
        print("  Ketik 'exit' untuk keluar, '/trace' untuk toggle jejak penalaran.")
        print("=" * 72)
        show_trace = bool(args.trace)
        while True:
            user_in = input("\nAnda> ").strip()
            if not user_in:
                continue
            if user_in.lower() in {"exit", "quit", "keluar"}:
                print("Copilot> Sesi agen selesai.")
                break
            if user_in.lower() == "/trace":
                show_trace = not show_trace
                print(f"Copilot> Mode thought trace: {'AKTIF' if show_trace else 'NONAKTIF'}.")
                continue
            res = agent.run(user_in)
            if show_trace:
                print(res.format_thought_trace())
            else:
                print(f"\nCopilot> {res.final_answer}")
    except MissingAPIKeyError as exc:
        print(f"[KONFIGURASI DIPERLUKAN] {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
