"""
Test Suite 04: Edge Cases & Stress Scenarios
--------------------------------------------
Memvalidasi:
- Over-constrained skill: ketiadaan kualifikasi teknisi ditolak secara elegan
- Over-capacity shift: beban kerja melebihi kapasitas shift ditolak CSP & GA
- Emergency Surge: pembagian beban tiket darurat serentak
- Single Technician: penjadwalan sekuensial hierarki prioritas
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.models import SkillCategory, Technician
from knowledge.data_loader import get_edge_case_scenarios, get_official_milestone2_tickets
from optimization.solver import run_csp_solver, run_ga_solver


def test_edge_case_unqualified_rejection():
    scenarios = get_edge_case_scenarios()
    tickets, techs = scenarios["over_constrained_no_skill"]

    csp_sol = run_csp_solver(tickets, techs)
    assert not csp_sol.is_valid, "CSP harus menolak ketiadaan kualifikasi teknisi"

    ga_sol = run_ga_solver(tickets, techs, generations=20, population_size=30)
    assert not ga_sol.is_valid, "GA harus menandai pelanggaran kualifikasi teknisi"


def test_edge_case_over_capacity_shift_rejection():
    tickets = get_official_milestone2_tickets()  # total durasi > 300 menit
    tight_tech = [
        Technician(
            tech_id="TECH-TIGHT",
            name="Teknisi Shift Pendek",
            skills={
                SkillCategory.ELECTRICAL,
                SkillCategory.NETWORK,
                SkillCategory.AV,
                SkillCategory.COMPUTING,
                SkillCategory.HVAC,
                SkillCategory.GENERAL,
            },
            max_work_minutes=120,
        )
    ]
    csp_sol = run_csp_solver(tickets, tight_tech)
    assert not csp_sol.is_valid

    ga_sol = run_ga_solver(tickets, tight_tech, generations=15, population_size=20)
    assert not ga_sol.is_valid


def test_edge_case_emergency_surge():
    from navigation.graph import FITE_UNIFIED_GRAPH

    scenarios = get_edge_case_scenarios()
    tickets, techs = scenarios["emergency_surge"]
    for t in tickets:
        assert t.location in FITE_UNIFIED_GRAPH, f"Lokasi surge tidak valid: {t.location}"

    csp_sol = run_csp_solver(tickets, techs)
    assert csp_sol.is_valid
    assert len(csp_sol.assignments) == len(tickets)
    for a in csp_sol.assignments:
        assert a.ticket.is_compatible_technician(a.technician)


def test_edge_case_single_technician():
    scenarios = get_edge_case_scenarios()
    tickets, techs = scenarios["single_technician"]

    csp_sol = run_csp_solver(tickets, techs)
    assert csp_sol.is_valid
    assert len(csp_sol.assignments) == 10
    for i in range(len(csp_sol.assignments) - 1):
        assert csp_sol.assignments[i].ticket.urgency.priority_rank >= csp_sol.assignments[i + 1].ticket.urgency.priority_rank
