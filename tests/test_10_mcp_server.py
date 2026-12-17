"""
Test Suite 10: FastMCP Operational Tools Server (Milestone 4)
---------------------------------------------------------------
Menguji seluruh 6 alat FastMCP melalui protokol `fastmcp.Client(mcp)`:
- Validasi skema Pydantic ketat & penanganan galat terstruktur (tanpa crash)
- Cek/buat/update tiket dengan pencegahan duplikasi & penegakan K3/SOP
- Cek teknisi & perangkat cadangan, rute A*/UCS & SLA, serta optimasi CSP/GA
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import mcp_server  # noqa: E402
from mcp_server import FacilityOpsStore, mcp, set_ops_store  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_ops_store(tmp_path):
    """Mengisolasi database SQLite ke direktori sementara pada setiap test."""
    store = FacilityOpsStore(db_path=tmp_path / "test_ops.db")
    set_ops_store(store)
    yield store
    set_ops_store(None)  # type: ignore[arg-type]


def _call(name: str, args: dict) -> dict:
    async def _run():
        async with create_connected_server_and_client_session(mcp._mcp_server) as client:
            res = await client.call_tool(name, args)
            structured = getattr(res, "structuredContent", None)
            if isinstance(structured, dict):
                if list(structured.keys()) == ["result"] and isinstance(structured["result"], dict):
                    return structured["result"]
                return structured
            if res.content:
                if res.isError:
                    return {
                        "ok": False,
                        "error": {
                            "code": "MCP_TOOL_ERROR",
                            "message": "FastMCP mengembalikan kegagalan protokol yang tidak tertangani.",
                            "hint": "Periksa validasi input pada server.",
                        },
                    }
                return json.loads(res.content[0].text)
            return {
                "ok": False,
                "error": {
                    "code": "MCP_TOOL_ERROR",
                    "message": "FastMCP mengembalikan kegagalan protokol yang tidak tertangani.",
                    "hint": "Periksa validasi input pada server.",
                },
            }

    return asyncio.run(_run())


def test_mcp_exposes_all_six_tools():
    async def _list():
        async with create_connected_server_and_client_session(mcp._mcp_server) as client:
            res = await client.list_tools()
            return {t.name: t.inputSchema for t in res.tools}

    schemas = asyncio.run(_list())
    names = set(schemas)
    expected = {
        "check_ticket_status",
        "create_maintenance_ticket",
        "update_ticket_status",
        "check_technician_and_equipment",
        "calculate_sla_and_route",
        "optimize_maintenance_schedule",
    }
    assert expected <= names
    assert all(schemas[name].get("additionalProperties") is False for name in expected)


def test_check_ticket_status_valid_and_not_found():
    ok_res = _call("check_ticket_status", {"ticket_id": "tk-020"})
    assert ok_res["ok"] is True
    assert ok_res["data"]["count"] == 1
    assert ok_res["data"]["tickets"][0]["facility"] == "Mati Listrik"

    miss_res = _call("check_ticket_status", {"ticket_id": "TK-999"})
    assert miss_res["ok"] is False
    assert miss_res["error"]["code"] == "TICKET_NOT_FOUND"
    assert "TK-020" in miss_res["error"]["hint"]

    bad_loc = _call("check_ticket_status", {"location": "Gedung Asing"})
    assert bad_loc["ok"] is False
    assert bad_loc["error"]["code"] == "INVALID_LOCATION"


def test_create_ticket_valid_duplicate_and_invalid():
    created = _call(
        "create_maintenance_ticket",
        {
            "location": "Labkom 715",
            "facility": "Proyektor",
            "issue_description": "Lampu proyektor kedip-kedip dan mati mendadak.",
            "practicum_active": True,
        },
    )
    assert created["ok"] is True
    assert created["data"]["created"] is True
    assert created["data"]["ticket"]["urgency"] == "tinggi"
    assert created["data"]["estimated_travel_minutes"] > 0

    dup = _call(
        "create_maintenance_ticket",
        {
            "location": "Labkom 715",
            "facility": "Proyektor",
            "issue_description": "Proyektor masih mati di Labkom 715.",
        },
    )
    assert dup["ok"] is True
    assert dup["data"]["created"] is False
    assert dup["data"]["duplicate_detected"] is True

    bad_fac = _call(
        "create_maintenance_ticket",
        {
            "location": "Kelas 711",
            "facility": "Mesin Kopi",
            "issue_description": "Mesin kopi rusak di kelas.",
        },
    )
    assert bad_fac["ok"] is False
    assert bad_fac["error"]["code"] == "INVALID_FACILITY"


def test_update_ticket_status_enforces_k3_qualification_and_transitions():
    # TECH-02 (Roy - Jaringan) dilarang menangani TK-020 (Mati Listrik)
    k3_fail = _call(
        "update_ticket_status",
        {"ticket_id": "TK-020", "new_status": "Assigned", "technician_id": "TECH-02"},
    )
    assert k3_fail["ok"] is False
    assert k3_fail["error"]["code"] == "QUALIFICATION_VIOLATION"
    assert "TECH-01" in k3_fail["error"]["hint"]

    # TECH-01 (Binsar - Kelistrikan) sah menangani TK-020
    k3_ok = _call(
        "update_ticket_status",
        {
            "ticket_id": "TK-020",
            "new_status": "Resolved",
            "technician_id": "TECH-01",
            "resolution_note": "MCB diganti dan tegangan normal.",
        },
    )
    assert k3_ok["ok"] is True
    assert k3_ok["data"]["ticket"]["status"] == "Resolved"

    # Transisi mundur Resolved -> Verified ditolak
    bad_trans = _call("update_ticket_status", {"ticket_id": "TK-020", "new_status": "Verified"})
    assert bad_trans["ok"] is False
    assert bad_trans["error"]["code"] == "INVALID_STATUS_TRANSITION"


def test_check_technicians_equipment_route_and_schedule():
    tech_res = _call(
        "check_technician_and_equipment",
        {"skill_filter": "ELECTRICAL", "equipment_query": "proyektor"},
    )
    assert tech_res["ok"] is True
    assert any(t["tech_id"] == "TECH-01" for t in tech_res["data"]["technicians"])
    assert any("Proyektor" in e["name"] for e in tech_res["data"]["spare_equipment"])

    route_res = _call(
        "calculate_sla_and_route",
        {"origin": "Posko Teknisi", "destination": "Labkom 725", "urgency": "tinggi"},
    )
    assert route_res["ok"] is True
    assert route_res["data"]["optimal_verified"] is True
    assert route_res["data"]["sla_hours"] == 2

    sched_res = _call("optimize_maintenance_schedule", {"algorithm": "csp"})
    assert sched_res["ok"] is True
    assert sched_res["data"]["is_valid"] is True
    assert sched_res["data"]["ticket_count"] == 10


def test_tools_reject_hallucinated_arguments_and_malformed_values():
    # FastMCP schema validation rejects undeclared properties before tool execution.
    extra_arg = _call("check_ticket_status", {"ticket_id": "TK-020", "invented_filter": "all"})
    assert extra_arg["ok"] is False
    assert extra_arg["error"]["code"] == "VALIDATION_ERROR"
    assert set(extra_arg["error"]) == {"code", "message", "hint"}

    invalid_ticket_id = _call("check_ticket_status", {"ticket_id": "TICKET-20"})
    assert invalid_ticket_id["ok"] is False
    assert invalid_ticket_id["error"]["code"] == "VALIDATION_ERROR"

    blank_ticket_id = _call("check_ticket_status", {"ticket_id": "   "})
    assert blank_ticket_id["ok"] is False
    assert blank_ticket_id["error"]["code"] == "VALIDATION_ERROR"

    blank_description = _call(
        "create_maintenance_ticket",
        {"location": "Labkom 715", "facility": "Proyektor", "issue_description": "    "},
    )
    assert blank_description["ok"] is False
    assert blank_description["error"]["code"] == "VALIDATION_ERROR"

    malformed_route = _call(
        "calculate_sla_and_route",
        {"destination": "", "urgency": "segera"},
    )
    assert malformed_route["ok"] is False
    assert malformed_route["error"]["code"] == "VALIDATION_ERROR"


def test_all_tool_payloads_use_consistent_success_and_error_envelopes():
    success = _call("check_ticket_status", {})
    assert success["ok"] is True
    assert set(success) == {"ok", "data"}

    errors = [
        _call("check_ticket_status", {"ticket_id": "TK-999"}),
        _call("create_maintenance_ticket", {
            "location": "Ruang Asing",
            "facility": "Proyektor",
            "issue_description": "Proyektor tidak menyala.",
        }),
        _call("update_ticket_status", {"ticket_id": "TK-020", "new_status": "Reported"}),
        _call("check_technician_and_equipment", {"skill_filter": 42}),
        _call("calculate_sla_and_route", {"destination": "Ruang Asing"}),
        _call("optimize_maintenance_schedule", {"algorithm": "quantum"}),
    ]
    for result in errors:
        assert result["ok"] is False
        assert set(result) == {"ok", "error"}
        assert set(result["error"]) == {"code", "message", "hint"}
        assert "Traceback" not in result["error"]["message"]
