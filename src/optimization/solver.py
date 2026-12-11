"""
Del-MaintOps Copilot - Unified Constraint Optimization Engine (solver.py)
-------------------------------------------------------------------------
Facade utama modul optimasi alokasi & penjadwalan multi-teknisi FITE IT Del:
- solve_maintenance_schedule (Fungsi orkestrator terpadu)
- run_csp_solver (AC-3 + MAC + Backtracking MRV/Degree/LCV)
- run_ga_solver (Algoritma Genetika dengan Elitisme, Turnamen & Memetic Local Search)
"""

from __future__ import annotations

import argparse
from typing import List, Optional, Sequence

from core.models import MaintenanceTicket, ScheduleSolution, Technician
from knowledge.data_loader import (
    get_default_technicians,
    get_official_milestone2_tickets,
)
from optimization.csp_solver import CSPSchedulingProblem, CSPSolver
from optimization.ga_solver import GeneticAlgorithmSolver


def solve_maintenance_schedule(
    tickets: Optional[List[MaintenanceTicket]] = None,
    technicians: Optional[List[Technician]] = None,
    algorithm: str = "csp",
    **kwargs,
) -> ScheduleSolution:
    """Memecahkan masalah keputusan alokasi dan urutan pengerjaan tiket fasilitas.

    Args:
        tickets: Daftar tiket kerusakan (default: 10 tiket resmi Milestone 2).
        technicians: Daftar teknisi yang bertugas (default: 3 teknisi standar FITE).
        algorithm: 'csp' (default, exact constraint satisfaction) atau 'ga' (genetic algorithm).
        kwargs: Parameter tambahan untuk solver (population_size, generations, random_seed,
            enforce_shift_capacity).

    Returns:
        ScheduleSolution yang memuat timeline penugasan, durasi pengerjaan,
        waktu tempuh, dan status validitas batasan (hard & soft).
    """
    if tickets is None:
        tickets = get_official_milestone2_tickets()
    if technicians is None:
        technicians = get_default_technicians()

    algo = algorithm.lower().strip()
    if algo == "csp":
        problem = CSPSchedulingProblem(
            tickets=tickets,
            technicians=technicians,
            enforce_shift_capacity=kwargs.get("enforce_shift_capacity", True),
        )
        solver = CSPSolver(problem=problem)
        return solver.solve()
    elif algo in ("ga", "genetic", "genetic_algorithm"):
        pop_size = kwargs.get("population_size", 60)
        gens = kwargs.get("generations", 100)
        solver = GeneticAlgorithmSolver(
            tickets=tickets,
            technicians=technicians,
            population_size=pop_size,
            generations=gens,
            random_seed=kwargs.get("random_seed", 42),
        )
        return solver.solve()
    else:
        raise ValueError(f"Algoritma tidak dikenal: {algorithm!r}. Gunakan 'csp' atau 'ga'.")


def run_csp_solver(
    tickets: Optional[List[MaintenanceTicket]] = None,
    technicians: Optional[List[Technician]] = None,
    enforce_shift_capacity: bool = True,
) -> ScheduleSolution:
    """Helper langsung untuk mengeksekusi CSP Solver."""
    return solve_maintenance_schedule(
        tickets,
        technicians,
        algorithm="csp",
        enforce_shift_capacity=enforce_shift_capacity,
    )


def run_ga_solver(
    tickets: Optional[List[MaintenanceTicket]] = None,
    technicians: Optional[List[Technician]] = None,
    generations: int = 100,
    population_size: int = 60,
    random_seed: Optional[int] = 42,
) -> ScheduleSolution:
    """Helper langsung untuk mengeksekusi GA Solver."""
    return solve_maintenance_schedule(
        tickets,
        technicians,
        algorithm="ga",
        generations=generations,
        population_size=population_size,
        random_seed=random_seed,
    )


def main(argv: Optional[Sequence[str]] = None) -> None:
    """Entry point CLI untuk menjalankan CSP dan/atau GA solver."""
    parser = argparse.ArgumentParser(
        description="Del-MaintOps Copilot Constraint Solver (CSP & GA)"
    )
    parser.add_argument(
        "--algo",
        choices=("both", "csp", "ga"),
        default="both",
        help="Algoritma solver yang dijalankan (default: both).",
    )
    parser.add_argument(
        "--generations",
        type=int,
        default=100,
        help="Jumlah generasi untuk GA solver (default: 100).",
    )
    parser.add_argument(
        "--pop-size",
        type=int,
        default=60,
        help="Ukuran populasi untuk GA solver (default: 60).",
    )
    args = parser.parse_args(argv)

    print("=" * 105)
    print("DEL-MAINTOPS COPILOT | MILESTONE 2: CONSTRAINT SOLVER")
    print("Fakultas Informatika dan Teknik Elektro (FITE) - Institut Teknologi Del")
    print("=" * 105)

    tickets = get_official_milestone2_tickets()
    technicians = get_default_technicians()

    print(f"\n[INFO] Memuat {len(tickets)} tiket kerusakan dummy resmi:")
    for t in tickets:
        print(
            f"  - {t.ticket_id} | {t.urgency.value.capitalize():<7} | "
            f"{t.facility:<12} | {t.location:<12} | {t.issue_description}"
        )

    if args.algo in ("both", "csp"):
        print("\n" + "=" * 35 + " 1. SOLUSI CSP (AC-3 + MAC + MRV/LCV) " + "=" * 35)
        csp_sol = run_csp_solver(tickets, technicians)
        print(csp_sol.summary_table())

    if args.algo in ("both", "ga"):
        print("\n" + "=" * 35 + " 2. SOLUSI GA (ELITIST + MEMETIC GA) " + "=" * 35)
        ga_sol = run_ga_solver(
            tickets,
            technicians,
            generations=args.generations,
            population_size=args.pop_size,
        )
        print(ga_sol.summary_table())
