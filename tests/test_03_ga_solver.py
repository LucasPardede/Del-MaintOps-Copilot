"""
Test Suite 03: Genetic Algorithm Solver (Milestone 2 Optimization & Scaling)
--------------------------------------------------------------------------
Memvalidasi:
- Solusi GA pada 10 tiket resmi FITE (100% Valid & 0 SLA lateness)
- Kepatuhan elitisme (best cost monoton tidak meningkat antargenerasi)
- Konvergensi dan validitas GA pada skenario kompleks 50 tiket
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.models import SkillCategory, Technician
from knowledge.data_loader import (
    generate_synthetic_tickets,
    get_default_technicians,
    get_official_milestone2_tickets,
)
from optimization.ga_solver import GeneticAlgorithmSolver


def test_ga_official_10_tickets():
    tickets = get_official_milestone2_tickets()
    techs = get_default_technicians()

    solver = GeneticAlgorithmSolver(
        tickets=tickets,
        technicians=techs,
        population_size=50,
        generations=60,
        random_seed=42,
    )
    solution = solver.solve()

    assert solution.is_valid
    assert len(solution.assignments) == 10
    assert solution.total_lateness_minutes == 0.0


def test_ga_elitism_monotonicity_and_improvement():
    tickets = generate_synthetic_tickets(25, seed=101)
    base = get_default_technicians()
    all_skills = set().union(*(t.skills for t in base))
    techs = base + [Technician("TECH-04", "Hotman", set(all_skills), "Posko Teknisi")]

    solver = GeneticAlgorithmSolver(
        tickets=tickets,
        technicians=techs,
        population_size=40,
        generations=40,
        elite_count=3,
        random_seed=123,
    )
    sol = solver.solve()
    assert sol.is_valid

    history = solver.convergence_history
    assert len(history) == 40
    for i in range(len(history) - 1):
        assert history[i + 1]["best_cost"] <= history[i]["best_cost"] + 1e-6
    assert history[-1]["best_cost"] <= history[0]["best_cost"]


def test_ga_complex_50_tickets_valid():
    tickets = generate_synthetic_tickets(50, seed=202)
    base = get_default_technicians()
    all_skills = set().union(*(t.skills for t in base))
    techs = base + [
        Technician("TECH-04", "Hotman", set(all_skills), "Posko Teknisi"),
        Technician("TECH-05", "Sandro", {SkillCategory.NETWORK, SkillCategory.ELECTRICAL, SkillCategory.GENERAL}, "Posko Teknisi"),
    ]
    sol = GeneticAlgorithmSolver(
        tickets=tickets,
        technicians=techs,
        population_size=50,
        generations=60,
        random_seed=42,
    ).solve()
    assert sol.is_valid, f"Pelanggaran GA 50 tiket: {sol.violations}"
    assert len(sol.assignments) == 50


def test_ga_complex_100_tickets_valid():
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
    sol = GeneticAlgorithmSolver(
        tickets=tickets,
        technicians=techs,
        population_size=50,
        generations=80,
        random_seed=42,
    ).solve()
    assert sol.is_valid, f"Pelanggaran GA 100 tiket: {sol.violations}"
    assert len(sol.assignments) == 100
    assert sol.total_lateness_minutes == 0.0
