"""
Del-MaintOps Copilot - Sensitivity Analysis & Edge Case Benchmarking Module
--------------------------------------------------------------------------
Milestone 2 (W04): Eksperimen Empiris, Analisis Sensitivitas, dan Pengujian Kasus Ekstrem.

Mengukur performa solver (CSP dan GA) terhadap:
1. Variasi Skala Masalah:
   - Skala Kecil (5 Tiket, 3 Teknisi)
   - Skala Sedang (10 Tiket Resmi Dummy, 3 Teknisi)
   - Skala Besar (25 Tiket, 4 Teknisi)
   - Skala Sangat Besar (50 Tiket, 5 Teknisi)
   - Skala Ekstrem (100 Tiket, 8 Teknisi)
2. Analisis Konvergensi:
   - CSP: Runtime (ms), pruned domain ratio, dan backtrack count.
   - GA: Kurva penurunan penalti / peningkatan fitness tiap generasi.
3. Kasus Ekstrem (Edge Cases):
   - Over-Constrained Skill (Ketiadaan teknisi berkompeten).
   - Over-Capacity Shift (Beban kerja melebihi batas shift harian).
   - Emergency Surge (Lonjakan tiket tingkat Tinggi secara simultan).
   - Single Technician (Beban kerja ekstrem pada 1 teknisi).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, List

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "src"))

from core.models import SkillCategory, Technician  # noqa: E402
from knowledge.data_loader import (  # noqa: E402
    generate_synthetic_tickets,
    get_default_technicians,
    get_edge_case_scenarios,
    get_official_milestone2_tickets,
)
from optimization.ga_solver import GeneticAlgorithmSolver  # noqa: E402
from optimization.solver import run_csp_solver, run_ga_solver  # noqa: E402


def _build_tech_pool(count: int) -> List[Technician]:
    """Menyusun pool teknisi realistis untuk skala besar tanpa melanggar kapasitas shift."""
    base = get_default_technicians()
    all_skills = set().union(*(t.skills for t in base))
    extras = [
        Technician("TECH-04", "Hotman (All-Rounder)", set(all_skills), "Posko Teknisi"),
        Technician("TECH-05", "Sandro (Jaringan & Listrik)", {SkillCategory.NETWORK, SkillCategory.ELECTRICAL, SkillCategory.GENERAL}, "Posko Teknisi"),
        Technician("TECH-06", "Dina (AV & Komputasi)", {SkillCategory.AV, SkillCategory.COMPUTING, SkillCategory.GENERAL}, "Posko Teknisi"),
        Technician("TECH-07", "Rudi (HVAC & Listrik)", {SkillCategory.HVAC, SkillCategory.ELECTRICAL, SkillCategory.GENERAL}, "Posko Teknisi"),
        Technician("TECH-08", "Nia (All-Rounder 2)", set(all_skills), "Posko Teknisi"),
    ]
    return (base + extras)[:count]


def run_scaling_benchmark() -> List[Dict[str, Any]]:
    """Menjalankan pengujian sensitivitas terhadap variasi ukuran masalah."""
    scenarios = [
        ("Skala Kecil (5 Tiket)", get_official_milestone2_tickets()[:5], _build_tech_pool(3)),
        ("Skala Sedang (10 Tiket)", get_official_milestone2_tickets(), _build_tech_pool(3)),
        ("Skala Besar (25 Tiket)", generate_synthetic_tickets(25, seed=101), _build_tech_pool(4)),
        ("Skala Sangat Besar (50 Tiket)", generate_synthetic_tickets(50, seed=202), _build_tech_pool(5)),
        ("Skala Ekstrem (100 Tiket)", generate_synthetic_tickets(100, seed=303), _build_tech_pool(8)),
    ]

    results = []
    for name, tickets, tech_pool in scenarios:
        t0 = time.perf_counter()
        csp_sol = run_csp_solver(tickets, tech_pool)
        csp_time_ms = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        ga_sol = run_ga_solver(tickets, tech_pool, generations=80, population_size=50)
        ga_time_ms = (time.perf_counter() - t0) * 1000

        results.append({
            "scenario": name,
            "ticket_count": len(tickets),
            "tech_count": len(tech_pool),
            "csp_time_ms": csp_time_ms,
            "csp_valid": csp_sol.is_valid,
            "csp_penalty": csp_sol.total_penalty,
            "csp_travel": csp_sol.total_travel_time_minutes,
            "csp_lateness": csp_sol.total_lateness_minutes,
            "csp_backtracks": csp_sol.explored_states_or_generations,
            "ga_time_ms": ga_time_ms,
            "ga_valid": ga_sol.is_valid,
            "ga_penalty": ga_sol.total_penalty,
            "ga_travel": ga_sol.total_travel_time_minutes,
            "ga_lateness": ga_sol.total_lateness_minutes,
            "ga_generations": ga_sol.explored_states_or_generations,
        })

    return results


def run_ga_convergence_experiment() -> List[Dict[str, float]]:
    """Merekam evolusi konvergensi kebugaran GA generasi per generasi pada 25 tiket."""
    tickets = generate_synthetic_tickets(25, seed=101)
    techs = _build_tech_pool(4)

    solver = GeneticAlgorithmSolver(
        tickets=tickets,
        technicians=techs,
        population_size=60,
        generations=60,
        random_seed=42,
    )
    solver.solve()
    return solver.convergence_history


def run_edge_case_benchmark() -> List[Dict[str, Any]]:
    """Menjalankan pengujian ketahanan terhadap skenario kasus ekstrem."""
    edge_scenarios = get_edge_case_scenarios()
    results = []

    for name, (tickets, techs) in edge_scenarios.items():
        csp_sol = run_csp_solver(tickets, techs)
        ga_sol = run_ga_solver(tickets, techs, generations=50, population_size=40)

        results.append({
            "edge_case_name": name,
            "ticket_count": len(tickets),
            "tech_count": len(techs),
            "csp_is_valid": csp_sol.is_valid,
            "csp_violations": csp_sol.violations,
            "csp_time_ms": csp_sol.computation_time_ms,
            "ga_is_valid": ga_sol.is_valid,
            "ga_violations": ga_sol.violations,
            "ga_time_ms": ga_sol.computation_time_ms,
        })

    return results


def print_sensitivity_report() -> None:
    """Menampilkan laporan visual teks hasil pengujian sensitivitas dan kasus ekstrem."""
    print("=" * 116)
    print("LAPORAN PENGUJIAN SENSITIVITAS & ANALISIS KONVERGENSI (MILESTONE 2)")
    print("Del-MaintOps Copilot - FITE IT Del")
    print("=" * 116)

    print("\n1. PENGUJIAN SKALABILITAS (5 Tiket s/d 100 Tiket)")
    print("-" * 116)
    print(
        f"{'Skenario Masalah':<30} | {'Tech':<4} | {'CSP (ms)':<10} | {'CSP Status':<12} | "
        f"{'GA (ms)':<10} | {'GA Status':<12} | {'CSP Penalti':<11} | {'GA Penalti':<11}"
    )
    print("-" * 116)

    scale_results = run_scaling_benchmark()
    for r in scale_results:
        csp_stat = "VALID" if r["csp_valid"] else "PELANGGARAN"
        ga_stat = "VALID" if r["ga_valid"] else "PELANGGARAN"
        print(
            f"{r['scenario']:<30} | {r['tech_count']:<4} | {r['csp_time_ms']:>7.2f} ms | {csp_stat:<12} | "
            f"{r['ga_time_ms']:>7.2f} ms | {ga_stat:<12} | {r['csp_penalty']:>11.1f} | {r['ga_penalty']:>11.1f}"
        )
    print("-" * 116)

    print("\n2. ANALISIS KONVERGENSI GENETIKA (Generasi 1 s/d 60 pada 25 Tiket Kompleks)")
    print("-" * 80)
    print(f"{'Generasi':<12} | {'Best Fitness':<16} | {'Best Cost/Penalti':<18} | {'Pelanggaran':<12}")
    print("-" * 80)

    history = run_ga_convergence_experiment()
    sample_gens = [1, 5, 10, 20, 30, 40, 50, 60]
    for h in history:
        if h["generation"] in sample_gens:
            print(
                f"{h['generation']:<12} | {h['best_fitness']:>14.2f} | "
                f"{h['best_cost']:>16.2f} | {int(h['violations_count']):<12}"
            )
    print("-" * 80)

    print("\n3. PENGUJIAN KASUS EKSTREM (EDGE CASES)")
    print("-" * 116)
    print(f"{'Nama Kasus Ekstrem':<32} | {'Tiket':<6} | {'Teknisi':<8} | {'Respon CSP':<28} | {'Respon GA':<28}")
    print("-" * 116)

    edge_results = run_edge_case_benchmark()
    for e in edge_results:
        csp_resp = "Solusi Ditemukan" if e["csp_is_valid"] else "Menolak (Overconstrained)"
        ga_resp = "Valid (Teroptimasi)" if e["ga_is_valid"] else "Pelanggaran Terdeteksi"
        print(
            f"{e['edge_case_name']:<32} | {e['ticket_count']:<6} | {e['tech_count']:<8} | "
            f"{csp_resp:<28} | {ga_resp:<28}"
        )
    print("-" * 116)


if __name__ == "__main__":
    print_sensitivity_report()
