"""
Del-MaintOps Copilot - Constraint Satisfaction Problem (CSP) Solver
-------------------------------------------------------------------
Modul inferensi batasan formal berkinerja tinggi (Skala Kecil hingga Kompleks):
- Pemodelan variabel X_i = Tech_i dengan domain D(X_i) terfilter kualifikasi SOP & shift.
- Urutan antrean per teknisi bersifat deterministik: (-priority_rank, request_time, ticket_id),
  menjamin 0 tabrakan slot, kepatuhan hierarki prioritas absolut, dan FIFO tie-breaker.
- AC-3 (Arc Consistency 3) untuk pemangkasan domain awal (pairwise skill & shift capacity).
- Backtracking Search dengan:
  - MRV (Minimum Remaining Values) + Degree Heuristic (tie-breaker)
  - LCV terpadu Workload/SLA/Travel-Aware (menghindari penumpukan beban & pelanggaran SLA)
  - Forward Checking kapasitas shift & trail-based undo (tanpa deepcopy yang lambat).
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple

from core.models import (
    MaintenanceTicket,
    ScheduleSolution,
    TaskAssignment,
    Technician,
)
from navigation.router import GLOBAL_DISTANCE_MATRIX, CampusDistanceMatrix


@dataclass(frozen=True)
class AssignmentValue:
    """Nilai domain: (ID Teknisi, Urutan Penugasan pada Teknisi)."""
    technician_id: str
    order_position: int = 0


class CSPSchedulingProblem:
    """Formalisasi representasi CSP Penjadwalan Teknisi FITE IT Del."""

    def __init__(
        self,
        tickets: List[MaintenanceTicket],
        technicians: List[Technician],
        distance_matrix: CampusDistanceMatrix = GLOBAL_DISTANCE_MATRIX,
        enforce_shift_capacity: bool = True,
    ) -> None:
        self.tickets = tickets
        self.technicians = {t.tech_id: t for t in technicians}
        self.distance_matrix = distance_matrix
        self.enforce_shift_capacity = enforce_shift_capacity

        self.variables: List[str] = [t.ticket_id for t in tickets]
        self.ticket_by_id: Dict[str, MaintenanceTicket] = {t.ticket_id: t for t in tickets}

        # Domain hanya berisi ID teknisi yang sah (karena urutan per teknisi deterministik
        # oleh (-priority_rank, request_time, ticket_id), ruang domain mengecil dari O(|K|*N) ke O(|K|)).
        self.domains: Dict[str, List[str]] = {}
        self._initialize_domains()

        self.neighbors: Dict[str, Set[str]] = {var: set() for var in self.variables}
        self._build_constraint_graph()

    def _initialize_domains(self) -> None:
        """Inisialisasi domain berdasarkan Unary Constraint (Kualifikasi & Kapasitas Tiket Tunggal)."""
        for ticket in self.tickets:
            valid_techs: List[str] = []
            for tech_id, tech in self.technicians.items():
                if not ticket.is_compatible_technician(tech):
                    continue
                if self.enforce_shift_capacity and ticket.estimated_duration_minutes > tech.max_work_minutes:
                    continue
                valid_techs.append(tech_id)
            self.domains[ticket.ticket_id] = valid_techs

    def _build_constraint_graph(self) -> None:
        """Membangun graf ketergantungan batasan biner antar variabel yang berbagi kandidat teknisi."""
        for i, var_i in enumerate(self.variables):
            dom_i = set(self.domains[var_i])
            for j in range(i + 1, len(self.variables)):
                var_j = self.variables[j]
                if dom_i & set(self.domains[var_j]):
                    self.neighbors[var_i].add(var_j)
                    self.neighbors[var_j].add(var_i)

    def is_consistent_binary(
        self,
        var1: str,
        tech1: str,
        var2: str,
        tech2: str,
    ) -> bool:
        """Pemeriksaan konsistensi biner antara dua tiket (kapasitas shift gabungan)."""
        if tech1 != tech2:
            return True
        if not self.enforce_shift_capacity:
            return True

        t1 = self.ticket_by_id[var1]
        t2 = self.ticket_by_id[var2]
        tech = self.technicians[tech1]
        travel_12 = self.distance_matrix.get_travel_time(t1.location, t2.location)
        min_pair_work = t1.estimated_duration_minutes + t2.estimated_duration_minutes + min(
            self.distance_matrix.get_travel_time(tech.base_location, t1.location),
            self.distance_matrix.get_travel_time(tech.base_location, t2.location),
        ) + travel_12
        return min_pair_work <= tech.max_work_minutes


class CSPSolver:
    """Solver CSP cepat dengan AC-3, MRV/Degree, Load/SLA-aware LCV, dan trail Forward Checking."""

    def __init__(self, problem: CSPSchedulingProblem, max_backtracks: int = 5000) -> None:
        self.problem = problem
        self.max_backtracks = max_backtracks
        self.backtrack_count: int = 0
        self.ac3_pruned_count: int = 0
        self.start_time: float = 0.0

    def ac3(self, domains: Optional[Dict[str, List[str]]] = None) -> bool:
        """Algoritma Arc Consistency 3 (AC-3)."""
        if domains is None:
            domains = self.problem.domains

        for var in self.problem.variables:
            if len(domains[var]) == 0:
                return False

        queue: deque[Tuple[str, str]] = deque()
        for xi in self.problem.variables:
            for xj in self.problem.neighbors[xi]:
                queue.append((xi, xj))

        while queue:
            xi, xj = queue.popleft()
            if self._revise(domains, xi, xj):
                if len(domains[xi]) == 0:
                    return False
                for xk in self.problem.neighbors[xi]:
                    if xk != xj:
                        queue.append((xk, xi))

        return True

    def _revise(self, domains: Dict[str, List[str]], xi: str, xj: str) -> bool:
        revised = False
        surviving: List[str] = []
        dom_j = domains[xj]

        for x in domains[xi]:
            if any(self.problem.is_consistent_binary(xi, x, xj, y) for y in dom_j):
                surviving.append(x)
            else:
                revised = True
                self.ac3_pruned_count += 1

        if revised:
            domains[xi] = surviving
        return revised

    def select_unassigned_variable(
        self,
        assignment: Dict[str, str],
        domains: Dict[str, List[str]],
    ) -> str:
        """MRV + Urgency Priority + Degree Heuristic sebagai tie-breaker."""
        unassigned = [v for v in self.problem.variables if v not in assignment]
        min_domain_size = min(len(domains[v]) for v in unassigned)
        candidates = [v for v in unassigned if len(domains[v]) == min_domain_size]

        if len(candidates) == 1:
            return candidates[0]

        # Prioritaskan tiket dengan urgensi tertinggi lalu FIFO, kemudian Degree tertinggi
        def score(var: str) -> Tuple[int, float, int]:
            t = self.problem.ticket_by_id[var]
            deg = sum(1 for nb in self.problem.neighbors[var] if nb not in assignment)
            return (-t.urgency.priority_rank, t.request_time.timestamp(), -deg)

        return min(candidates, key=score)

    def _simulate_tech_queue(
        self,
        tech_id: str,
        tickets_for_tech: List[MaintenanceTicket],
        base_start: datetime,
    ) -> Tuple[int, int, int]:
        """Simulasi cepat satu antrean teknisi -> (total_work_min, total_lateness_min, total_travel_min)."""
        tech = self.problem.technicians[tech_id]
        ordered = sorted(
            tickets_for_tech,
            key=lambda t: (-t.urgency.priority_rank, t.request_time, t.ticket_id),
        )
        cur_loc = tech.base_location
        cur_time = base_start
        total_travel = 0
        total_lateness = 0
        total_work = 0

        for t in ordered:
            travel = self.problem.distance_matrix.get_travel_time(cur_loc, t.location)
            arrival = cur_time + timedelta(minutes=travel)
            start = max(arrival, t.request_time)
            finish = start + timedelta(minutes=t.estimated_duration_minutes)
            lateness = max(0, int((finish - t.deadline).total_seconds() / 60))
            total_travel += travel
            total_lateness += lateness
            total_work += t.estimated_duration_minutes + travel
            cur_loc = t.location
            cur_time = finish

        return total_work, total_lateness, total_travel

    def order_domain_values(
        self,
        var: str,
        assignment: Dict[str, str],
        domains: Dict[str, List[str]],
        tech_queues: Dict[str, List[MaintenanceTicket]],
        base_start: datetime,
    ) -> List[str]:
        """LCV terpadu Workload, SLA Lateness, & Travel Time."""
        cand = domains[var]
        if len(cand) <= 1:
            return cand

        ticket = self.problem.ticket_by_id[var]

        def value_cost(tech_id: str) -> Tuple[int, int, int, int]:
            projected = tech_queues[tech_id] + [ticket]
            work, lateness, travel = self._simulate_tech_queue(tech_id, projected, base_start)
            # Hitung potensi penyempitan domain tetangga (LCV)
            conflicts = sum(
                1
                for nb in self.problem.neighbors[var]
                if nb not in assignment and tech_id in domains[nb]
            )
            return (lateness, work, travel, conflicts)

        return sorted(cand, key=value_cost)

    def _fail_solution(self, message: str, elapsed_ms: float) -> ScheduleSolution:
        return ScheduleSolution(
            assignments=[],
            is_valid=False,
            total_makespan_minutes=0,
            total_travel_time_minutes=0,
            total_lateness_minutes=0,
            total_penalty=float("inf"),
            violations=[message],
            algorithm_name="CSP Solver (AC-3 + MAC + MRV/Degree/LCV)",
            computation_time_ms=elapsed_ms,
            explored_states_or_generations=self.backtrack_count,
        )

    def solve(self) -> ScheduleSolution:
        """Eksekusi pencarian solusi CSP."""
        self.backtrack_count = 0
        self.ac3_pruned_count = 0
        self.start_time = time.perf_counter()

        if not self.problem.variables:
            return self._build_schedule_solution({}, 0.0)

        working_domains: Dict[str, List[str]] = {
            v: list(d) for v, d in self.problem.domains.items()
        }

        if not self.ac3(working_domains):
            elapsed_ms = (time.perf_counter() - self.start_time) * 1000
            return self._fail_solution(
                "Domain awal inkonsisten (AC-3 gagal memangkas - ketiadaan kualifikasi / overconstrained)",
                elapsed_ms,
            )

        # Cek batas kapasitas total shift global sebelum backtracking (fail-fast)
        if self.problem.enforce_shift_capacity:
            total_min_service = sum(t.estimated_duration_minutes for t in self.problem.tickets)
            total_shift_cap = sum(tech.max_work_minutes for tech in self.problem.technicians.values())
            if total_min_service > total_shift_cap:
                elapsed_ms = (time.perf_counter() - self.start_time) * 1000
                return self._fail_solution(
                    f"Kapasitas shift terlampaui: total durasi kerja {total_min_service} mnt > kapasitas {total_shift_cap} mnt",
                    elapsed_ms,
                )

        base_start = min(t.request_time for t in self.problem.tickets)
        raw_assignment: Dict[str, str] = {}
        tech_queues: Dict[str, List[MaintenanceTicket]] = {tid: [] for tid in self.problem.technicians}
        tech_service_mins: Dict[str, int] = {tid: 0 for tid in self.problem.technicians}

        # Fase 1: Wajib 0 keterlambatan SLA (Hard Feasibility)
        result = self._backtrack(
            raw_assignment,
            working_domains,
            tech_queues,
            tech_service_mins,
            base_start,
            require_zero_lateness=True,
        )

        # Fase 2 (Fallback): Jika tidak ada jadwal dengan 0 lateness, cari jadwal terbaik patuh shift/skill
        if result is None:
            self.backtrack_count = 0
            fallback_domains: Dict[str, List[str]] = {
                v: list(d) for v, d in self.problem.domains.items()
            }
            if self.problem.ac3_ok if hasattr(self.problem, "ac3_ok") else self.ac3(fallback_domains):
                result = self._backtrack(
                    {},
                    fallback_domains,
                    {tid: [] for tid in self.problem.technicians},
                    {tid: 0 for tid in self.problem.technicians},
                    base_start,
                    require_zero_lateness=False,
                )

        elapsed_ms = (time.perf_counter() - self.start_time) * 1000

        if result is None:
            return self._fail_solution(
                "Tidak ditemukan penugasan yang memenuhi seluruh batasan shift dan kualifikasi",
                elapsed_ms,
            )

        return self._build_schedule_solution(result, elapsed_ms)

    def _backtrack(
        self,
        assignment: Dict[str, str],
        domains: Dict[str, List[str]],
        tech_queues: Dict[str, List[MaintenanceTicket]],
        tech_service_mins: Dict[str, int],
        base_start: datetime,
        require_zero_lateness: bool = True,
    ) -> Optional[Dict[str, str]]:
        if len(assignment) == len(self.problem.variables):
            return assignment

        if self.backtrack_count >= self.max_backtracks:
            return None

        self.backtrack_count += 1
        var = self.select_unassigned_variable(assignment, domains)
        ticket = self.problem.ticket_by_id[var]

        for tech_id in self.order_domain_values(var, assignment, domains, tech_queues, base_start):
            tech = self.problem.technicians[tech_id]
            new_service_sum = tech_service_mins[tech_id] + ticket.estimated_duration_minutes
            if self.problem.enforce_shift_capacity and new_service_sum > tech.max_work_minutes:
                continue

            # Forward check cepat dengan trail perubahan (tanpa deepcopy)
            assignment[var] = tech_id
            tech_queues[tech_id].append(ticket)
            tech_service_mins[tech_id] = new_service_sum

            pruned_trail: List[Tuple[str, List[str]]] = []
            inference_ok = True

            cur_work, cur_lateness, _ = self._simulate_tech_queue(tech_id, tech_queues[tech_id], base_start)
            if require_zero_lateness and cur_lateness > 0:
                inference_ok = False
            elif self.problem.enforce_shift_capacity:
                if cur_work > tech.max_work_minutes:
                    inference_ok = False
                else:
                    # Cek kapasitas tersisa terhadap variabel singleton yang wajib ke tech_id
                    reserved_singleton = sum(
                        self.problem.ticket_by_id[v].estimated_duration_minutes
                        for v in self.problem.variables
                        if v not in assignment and domains[v] == [tech_id]
                    )
                    if cur_work + reserved_singleton > tech.max_work_minutes:
                        inference_ok = False

                if inference_ok:
                    remaining_cap = tech.max_work_minutes - cur_work
                    for nb in self.problem.neighbors[var]:
                        if nb in assignment:
                            continue
                        nb_ticket = self.problem.ticket_by_id[nb]
                        if tech_id in domains[nb] and nb_ticket.estimated_duration_minutes > remaining_cap:
                            pruned_trail.append((nb, domains[nb]))
                            new_dom = [d for d in domains[nb] if d != tech_id]
                            domains[nb] = new_dom
                            if not new_dom:
                                inference_ok = False
                                break

            if inference_ok:
                result = self._backtrack(
                    assignment,
                    domains,
                    tech_queues,
                    tech_service_mins,
                    base_start,
                    require_zero_lateness=require_zero_lateness,
                )
                if result is not None:
                    return result

            # Undo perubahan trail (O(k) bukan O(N*|D|))
            for nb, old_dom in pruned_trail:
                domains[nb] = old_dom
            tech_service_mins[tech_id] -= ticket.estimated_duration_minutes
            tech_queues[tech_id].pop()
            del assignment[var]

        return None

    def _build_schedule_solution(
        self,
        assignment: Dict[str, str],
        computation_time_ms: float,
    ) -> ScheduleSolution:
        tech_queues: Dict[str, List[MaintenanceTicket]] = {t_id: [] for t_id in self.problem.technicians}
        for ticket_id, tech_id in assignment.items():
            tech_queues[tech_id].append(self.problem.ticket_by_id[ticket_id])

        for t_id in tech_queues:
            tech_queues[t_id].sort(
                key=lambda t: (-t.urgency.priority_rank, t.request_time, t.ticket_id)
            )

        assignments: List[TaskAssignment] = []
        total_travel_minutes = 0
        total_lateness_minutes = 0
        total_penalty = 0.0
        makespan = 0.0
        tech_workloads: Dict[str, int] = {t_id: 0 for t_id in self.problem.technicians}
        violations: List[str] = []

        base_start = (
            min(t.request_time for t in self.problem.tickets)
            if self.problem.tickets
            else datetime(2026, 10, 2, 8, 0)
        )

        for t_id, queue in tech_queues.items():
            tech = self.problem.technicians[t_id]
            current_location = tech.base_location
            current_time = base_start

            for ticket in queue:
                travel_time = self.problem.distance_matrix.get_travel_time(current_location, ticket.location)
                arrival_time = current_time + timedelta(minutes=travel_time)

                start_work_time = max(arrival_time, ticket.request_time)
                wait_time = max(0, int((start_work_time - ticket.request_time).total_seconds() / 60))
                finish_work_time = start_work_time + timedelta(minutes=ticket.estimated_duration_minutes)

                deadline = ticket.deadline
                sla_violated = finish_work_time > deadline
                lateness = max(0, int((finish_work_time - deadline).total_seconds() / 60))

                urgency_multiplier = ticket.urgency.priority_rank * 2.0
                task_penalty = (lateness * urgency_multiplier) + (travel_time * 0.5)

                if sla_violated:
                    violations.append(
                        f"Tiket {ticket.ticket_id} ({ticket.urgency.value}) melampaui SLA {lateness} menit!"
                    )

                assignments.append(
                    TaskAssignment(
                        ticket=ticket,
                        technician=tech,
                        start_time=start_work_time,
                        finish_time=finish_work_time,
                        travel_time_minutes=travel_time,
                        wait_time_minutes=wait_time,
                        sla_violated=sla_violated,
                        lateness_minutes=lateness,
                        penalty=task_penalty,
                    )
                )

                total_travel_minutes += travel_time
                total_lateness_minutes += lateness
                total_penalty += task_penalty
                tech_workloads[t_id] += ticket.estimated_duration_minutes + travel_time

                current_location = ticket.location
                current_time = finish_work_time

            if self.problem.enforce_shift_capacity and tech_workloads[t_id] > tech.max_work_minutes:
                violations.append(
                    f"Teknisi {tech.name} melebihi kapasitas shift ({tech_workloads[t_id]} > {tech.max_work_minutes} mnt)."
                )

            duration_since_base = (current_time - base_start).total_seconds() / 60
            if duration_since_base > makespan:
                makespan = duration_since_base

        assignments.sort(key=lambda a: a.start_time)

        return ScheduleSolution(
            assignments=assignments,
            is_valid=(len(violations) == 0),
            total_makespan_minutes=makespan,
            total_travel_time_minutes=float(total_travel_minutes),
            total_lateness_minutes=float(total_lateness_minutes),
            total_penalty=total_penalty,
            violations=violations,
            technician_workloads=tech_workloads,
            algorithm_name="CSP Solver (AC-3 + MAC + MRV/Degree/LCV)",
            computation_time_ms=computation_time_ms,
            explored_states_or_generations=self.backtrack_count,
        )
