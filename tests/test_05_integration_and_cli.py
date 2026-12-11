"""
Test Suite 05: End-to-End Integration & CLI Flow (M1 + M2 Continuity)
---------------------------------------------------------------------
Memvalidasi alur berkesinambungan:
1. Distance matrix & Dijkstra/UCS continuity
2. Solver facade & error handling
3. Deteksi kategori SOP, klasifikasi urgensi, duplikasi & ID generator
4. Siklus hidup tiket pada DelMaintOpsAppCLI (Report -> Queue -> Process -> Resolved)
"""

from __future__ import annotations

import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.models import Ticket
from interfaces.cli_app import (
    DelMaintOpsAppCLI,
    TicketRecord,
    find_relevant_sop,
    generate_ticket_id,
    infer_default_urgency,
    is_duplicate,
)
from knowledge.sops import SOP_KB, classify_urgency, detect_category, find_sop
from navigation.router import GLOBAL_DISTANCE_MATRIX, shortest_path_dijkstra
from optimization.solver import solve_maintenance_schedule


def test_distance_matrix_and_dijkstra():
    path, cost = shortest_path_dijkstra(
        GLOBAL_DISTANCE_MATRIX.topology, "Posko Teknisi", "Labkom 725"
    )
    assert cost > 0
    assert path[0] == "Posko Teknisi" and path[-1] == "Labkom 725"
    assert GLOBAL_DISTANCE_MATRIX.get_travel_time("Posko Teknisi", "Labkom 725") == cost
    assert GLOBAL_DISTANCE_MATRIX.get_travel_time("Kelas 711", "Kelas 711") == 0
    assert GLOBAL_DISTANCE_MATRIX.get_travel_time("Lab Jaringan", "Kelas 721") > 0


def test_solve_maintenance_schedule_facade():
    sol_csp = solve_maintenance_schedule(algorithm="csp")
    assert sol_csp.is_valid and len(sol_csp.assignments) == 10

    sol_ga = solve_maintenance_schedule(algorithm="ga", generations=30, population_size=30)
    assert sol_ga.is_valid and len(sol_ga.assignments) == 10

    with pytest.raises(ValueError):
        solve_maintenance_schedule(algorithm="unknown_algo")


def test_sop_detection_and_urgency_rules():
    assert detect_category("proyektor tidak menyala di kelas") == "SOP-01"
    assert detect_category("AC bocor dan tidak dingin") == "SOP-02"
    assert detect_category("koneksi LAN mati total") == "SOP-03"
    assert detect_category("toilet lantai 1 tersumbat") == "SOP-04"
    assert detect_category("ada suara aneh dari langit-langit") is None

    assert classify_urgency("SOP-01") == "tinggi"
    assert classify_urgency("SOP-02", exam_or_practicum_room=False) == "sedang"
    assert classify_urgency("SOP-02", exam_or_practicum_room=True) == "tinggi"
    assert classify_urgency("SOP-03", practicum_active=False) == "sedang"
    assert classify_urgency("SOP-03", practicum_active=True) == "kritis"
    assert classify_urgency("SOP-04", safety_or_sanitation=False) == "rendah"
    assert classify_urgency("SOP-04", safety_or_sanitation=True) == "tinggi"

    assert set(SOP_KB.keys()) == {"SOP-01", "SOP-02", "SOP-03", "SOP-04"}
    assert find_sop("jaringan") == ["SOP-03"]
    assert find_sop("printer") == []


def test_cli_helpers_and_duplicate_detection():
    assert find_relevant_sop("infokus tidak menyala")["id"] == "SOP-01"
    assert find_relevant_sop("makanan kantin basi") is None
    assert infer_default_urgency("jaringan lab mati", during_practicum=True) == "kritis"
    assert infer_default_urgency("keluhan tak dikenal") == "rendah"

    existing = [Ticket(0, "TKT-001", "Lab RPL", "AC mati", "sedang")]
    assert is_duplicate(existing, "Lab RPL", "AC mati") is not None
    assert is_duplicate(existing, "Lab RPL", "infokus mati") is None

    counter = itertools.count(1)
    assert [generate_ticket_id(counter) for _ in range(3)] == ["TKT-001", "TKT-002", "TKT-003"]


def test_cli_app_lifecycle_report_to_resolved():
    app = DelMaintOpsAppCLI()
    ticket = app.queue.push("TKT-001", "Lab Jaringan", "jaringan mati", "kritis")
    app.records["TKT-001"] = TicketRecord(ticket=ticket, sop_id="SOP-03")
    assert len(app.queue) == 1

    app.flow_proses()
    assert len(app.queue) == 0
    assert len(app.history) == 1
    resolved = app.history[0]
    assert resolved.status == "Resolved"
    assert resolved.route_ucs == ["Posko Teknisi", "Lab RPL", "Lab Jaringan"]
    assert resolved.route_cost == 5.0
