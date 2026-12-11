"""
Del-MaintOps Copilot - Root Entry Point (mcp_server.py)
-------------------------------------------------------
Pintu masuk eksekusi FastMCP Server langsung dari root repositori:
    uv run python mcp_server.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from agent.mcp_server import (  # noqa: E402
    assign_technician_to_ticket,
    calculate_optimal_route,
    check_spare_part_inventory,
    configure_server,
    create_maintenance_ticket,
    get_ticket_status,
    main,
    mcp,
    optimize_technician_schedule,
    reset_server_instances,
    search_sop_knowledge,
    update_ticket_status,
)

__all__ = [
    "assign_technician_to_ticket",
    "calculate_optimal_route",
    "check_spare_part_inventory",
    "configure_server",
    "create_maintenance_ticket",
    "get_ticket_status",
    "main",
    "mcp",
    "optimize_technician_schedule",
    "reset_server_instances",
    "search_sop_knowledge",
    "update_ticket_status",
]

if __name__ == "__main__":
    main()
