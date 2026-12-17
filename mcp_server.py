"""Compatibility entry point for the canonical FastMCP server in ``src``."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from src.mcp_server import (  # noqa: E402
    FacilityOpsStore,
    calculate_sla_and_route,
    check_ticket_status,
    check_technician_and_equipment,
    create_maintenance_ticket,
    get_ops_store,
    mcp,
    optimize_maintenance_schedule,
    set_ops_store,
    update_ticket_status,
)

__all__ = [
    "FacilityOpsStore",
    "calculate_sla_and_route",
    "check_ticket_status",
    "check_technician_and_equipment",
    "create_maintenance_ticket",
    "get_ops_store",
    "mcp",
    "optimize_maintenance_schedule",
    "set_ops_store",
    "update_ticket_status",
]

if __name__ == "__main__":
    mcp.run()
