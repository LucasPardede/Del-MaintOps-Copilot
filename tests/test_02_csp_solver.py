"""
Test Suite 02: CSP Constraint Solver (Milestone 2 Core & Complex Scaling)
-------------------------------------------------------------------------
Memvalidasi:
- Penyelesaian 10 tiket resmi tanpa pelanggaran batasan
- Kepatuhan batasan kualifikasi SOP, prioritas absolut, dan kapasitas shift
- Deteksi domain kosong AC-3 pada over-constrained
- Efisiensi & validitas CSP pada kasus kompleks (50 tiket, 5 teknisi)
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.models import MaintenanceTicket, SkillCategory, Technician, UrgencyLevel
from knowledge.data_loader import (
    generate_synthetic_tickets,
    get_default_technicians,
    get_official_milestone2_tickets,
)
from optimization.csp_solver import CSPSchedulingProblem, CSPSolver


def test_csp_official_10_tickets():
    tickets = get_official_milestone2_tickets()
    techs = get_default_technicians()

    problem = CSPSchedulingProblem(tickets=tickets, technicians=techs)
    solver = CSPSolver(problem)
    solution = solver.solve()

    assert solution.is_valid
    assert len(solution.assignments) == 10
    assert solution.total_lateness_minutes == 0.0

    tech_tasks = {}
    for a in solution.assignments:
        assert a.ticket.is_compatible_technician(a.technician)
        tech_tasks.setdefault(a.technician.tech_id, []).append(a)

    for tech_id, tasks in tech_tasks.items():
        for i in range(len(tasks) - 1):
            assert tasks[i].ticket.urgency.priority_rank >= tasks[i + 1].ticket.urgency.priority_rank


def test_ac3_pruning_detects_empty_domain_on_unsupported_ticket():
    unsupported_ticket = [
        MaintenanceTicket(
            ticket_id="TEST-FAIL",
            location="Labkom 725",
            facility="Mati Listrik",
            issue_description="MCB jebol",
            request_time=datetime(2026, 10, 2, 8, 0),
            urgency=UrgencyLevel.TINGGI,
            required_skill=SkillCategory.ELECTRICAL,
        )
    ]
    net_only_tech = [Technician(tech_id="T-NET", name="Net Only", skills={SkillCategory.NETWORK})]

    problem = CSPSchedulingProblem(tickets=unsupported_ticket, technicians=net_only_tech)
    sol = CSPSolver(problem).solve()
    assert not sol.is_valid


def test_csp_complex_50_tickets_fast_and_valid():
    tickets = generate_synthetic_tickets(50, seed=202)
    base = get_default_technicians()
    all_skills = set().union(*(t.skills for t in base))
    techs = base + [
        Technician("TECH-04", "Hotman", set(all_skills), "Posko Teknisi"),
        Technician("TECH-05", "Sandro", {SkillCategory.NETWORK, SkillCategory.ELECTRICAL, SkillCategory.GENERAL}, "Posko Teknisi"),
    ]

    sol = CSPSolver(CSPSchedulingProblem(tickets=tickets, technicians=techs)).solve()
    assert sol.is_valid, f"Pelanggaran CSP 50 tiket: {sol.violations}"
    assert len(sol.assignments) == 50
    assert sol.computation_time_ms < 500.0


def test_csp_complex_100_tickets_and_sla_backtracking():
    tickets = generate_synthetic_tickets(100, seed=303)
    base = get_default_technicians()
    all_skills = set().union(*(t.skills for t in base))
    techs = base + [
        Technician("TECH-04", "Hotman", set(all_skills), "Posko Teknisi"),
        Technician("TECH-05", "Sandro", {SkillCategory.NETWORK, SkillCategory.ELECTRICAL, SkillCategory.GENERAL}, "Posko Teknisi"),
        Technician("TECH-06", "Dina", {SkillCategory.AV, SkillCategory.COMPUTING, SkillCategory.GENERAL}, "Posko Teknisi"),
        Technician("TECH-07", "Rudi", {SkillCategory.HVAC, SkillCategory.ELECTRICAL, SkillCategory.GENERAL}, "Posko Teknisi"),
        Technician("TECH-08", "Nia", set(all_skills), "Posko Teknisi"),
    ]
    sol = CSPSolver(CSPSchedulingProblem(tickets=tickets, technicians=techs)).solve()
    assert sol.is_valid, f"Pelanggaran CSP 100 tiket: {sol.violations}"
    assert len(sol.assignments) == 100
    assert sol.total_lateness_minutes == 0.0
    assert sol.computation_time_ms < 1000.0
