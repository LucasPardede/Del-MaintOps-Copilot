"""
Del-MaintOps Copilot - Root Entry Point (solver.py)
-------------------------------------------------
Pintu masuk eksekusi langsung dari root repositori:
    uv run python solver.py
    uv run python solver.py --algo csp
    uv run python solver.py --algo ga --generations 100 --pop-size 60
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from optimization.solver import (  # noqa: E402
    main,
    run_csp_solver,
    run_ga_solver,
    solve_maintenance_schedule,
)

__all__ = [
    "main",
    "run_csp_solver",
    "run_ga_solver",
    "solve_maintenance_schedule",
]

if __name__ == "__main__":
    main()
