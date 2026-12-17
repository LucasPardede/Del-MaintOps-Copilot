"""
Del-MaintOps Copilot - Genetic Algorithm (GA) Solver
---------------------------------------------------
Modul optimasi evolusioner berkinerja tinggi (Skala Kecil hingga Kompleks):
- Representasi kromosom (indeks teknisi, bobot urutan intra-prioritas)
- Evaluasi kebugaran cepat berbasis aritmetika integer (tanpa alokasi datetime berulang)
- Penalti Hard Constraints: Kualifikasi SOP, Prioritas Absolut, dan Kapasitas Shift
- Penalti Soft Constraints: SLA Lateness, Travel Time, Makespan, Workload Variance
- Seleksi Turnamen (k=3), Two-Point Crossover, Mutasi Terarah (Load-Rebalance + Jitter)
- Elitisme (E=3) + Memetic Local Search ringan pada individu elit terbaik.
"""

from __future__ import annotations

import copy
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from core.models import (
    MaintenanceTicket,
    ScheduleSolution,
    TaskAssignment,
    Technician,
    UrgencyLevel,
)
from navigation.router import GLOBAL_DISTANCE_MATRIX, CampusDistanceMatrix


@dataclass
class Chromosome:
    """Individu solusi genetika: list of (technician_index, priority_weight)."""
    genes: List[Tuple[int, float]]
    fitness: float = 0.0
    cost: float = float("inf")
    violations_count: int = 0
    raw_schedule: Optional[ScheduleSolution] = None


class GeneticAlgorithmSolver:
    """Solver penjadwalan berbasis Algoritma Genetika dengan Elitisme & Memetic Local Search."""

    def __init__(
        self,
        tickets: List[MaintenanceTicket],
        technicians: List[Technician],
        population_size: int = 60,
        generations: int = 100,
        crossover_rate: float = 0.85,
        mutation_rate: float = 0.20,
        tournament_size: int = 3,
        elite_count: int = 3,
        distance_matrix: CampusDistanceMatrix = GLOBAL_DISTANCE_MATRIX,
        random_seed: Optional[int] = 42,
    ) -> None:
        self.tickets = tickets
        self.technicians = technicians
        self.tech_count = len(technicians)
        self.ticket_count = len(tickets)
        self.population_size = max(population_size, elite_count + 2)
        self.generations = generations
        self.crossover_rate = crossover_rate
        self.mutation_rate = mutation_rate
        self.tournament_size = min(tournament_size, self.population_size)
        self.elite_count = min(elite_count, self.population_size)
        self.distance_matrix = distance_matrix
        self._rng = random.Random(random_seed)

        self.base_start = (
            min(t.request_time for t in self.tickets)
            if self.tickets
            else datetime(2026, 10, 2, 8, 0)
        )

        # Precompute data numerik agar evaluasi populasi ribuan kali sangat cepat
        self._ticket_meta: List[Tuple[int, int, int, int, str]] = []
        self._compat_matrix: List[List[bool]] = []
        self.valid_tech_indices: List[List[int]] = []

        for ticket in self.tickets:
            req_min = int((ticket.request_time - self.base_start).total_seconds() // 60)
            dl_min = int((ticket.deadline - self.base_start).total_seconds() // 60)
            self._ticket_meta.append((
                ticket.urgency.priority_rank,
                req_min,
                dl_min,
                ticket.estimated_duration_minutes,
                ticket.location,
            ))
            compat_row = [ticket.is_compatible_technician(tech) for tech in self.technicians]
            self._compat_matrix.append(compat_row)
            indices = [idx for idx, ok in enumerate(compat_row) if ok]
            if not indices:
                indices = list(range(self.tech_count))
            self.valid_tech_indices.append(indices)

        self._tech_base_locs = [t.base_location for t in self.technicians]
        self._tech_max_work = [t.max_work_minutes for t in self.technicians]
        self.convergence_history: List[Dict[str, float]] = []

    def _initialize_population(self) -> List[Chromosome]:
        population: List[Chromosome] = []

        # Individu 0: Greedy SLA-aware + least-loaded berbasis urutan prioritas
        # Individu sisanya: random bervariasi agar terjadi eksplorasi & konvergensi bertahap
        for p_idx in range(self.population_size):
            genes: List[Tuple[int, float]] = [(0, 0.0)] * self.ticket_count
            if p_idx == 0:
                loads = [0] * self.tech_count
                cur_locs = list(self._tech_base_locs)
                cur_mins = [0] * self.tech_count
                order = sorted(
                    range(self.ticket_count),
                    key=lambda i: (-self._ticket_meta[i][0], self._ticket_meta[i][1], i),
                )
                for t_idx in order:
                    valid_pool = self.valid_tech_indices[t_idx]
                    _, req_min, dl_min, dur_min, loc = self._ticket_meta[t_idx]

                    def _greedy_key(idx: int) -> Tuple[int, int, int]:
                        trv = self.distance_matrix.get_travel_time(cur_locs[idx], loc)
                        start_w = max(cur_mins[idx] + trv, req_min)
                        fin_w = start_w + dur_min
                        late = max(0, fin_w - dl_min)
                        return (late, loads[idx] + trv + dur_min, trv)

                    selected_tech = min(valid_pool, key=_greedy_key)
                    trv = self.distance_matrix.get_travel_time(cur_locs[selected_tech], loc)
                    cur_mins[selected_tech] = max(cur_mins[selected_tech] + trv, req_min) + dur_min
                    cur_locs[selected_tech] = loc
                    loads[selected_tech] += dur_min + trv
                    genes[t_idx] = (selected_tech, -float(req_min))
            else:
                for t_idx in range(self.ticket_count):
                    valid_pool = self.valid_tech_indices[t_idx]
                    selected_tech = self._rng.choice(valid_pool)
                    weight = -float(self._ticket_meta[t_idx][1]) + self._rng.uniform(-60.0, 60.0)
                    genes[t_idx] = (selected_tech, weight)

            chrom = Chromosome(genes=genes)
            self._evaluate_fitness(chrom)
            population.append(chrom)

        return population

    def _evaluate_cost_fast(self, genes: List[Tuple[int, float]]) -> Tuple[float, int, List[int]]:
        """Evaluasi cepat biaya, jumlah pelanggaran, dan workload per teknisi."""
        queues: List[List[Tuple[int, int, float, int]]] = [[] for _ in range(self.tech_count)]
        for t_idx, (tech_idx, weight) in enumerate(genes):
            rank, req_min, _, _, _ = self._ticket_meta[t_idx]
            # Urutkan sesuai prioritas absolut (-rank), lalu bobot genetik (-weight) untuk urutan intra-urgensi
            queues[tech_idx].append((-rank, -weight, float(req_min), t_idx))

        total_penalty = 0.0
        total_travel = 0
        makespan = 0
        violations_count = 0
        workloads = [0] * self.tech_count

        for tech_idx in range(self.tech_count):
            q = queues[tech_idx]
            if not q:
                continue
            q.sort()
            cur_loc = self._tech_base_locs[tech_idx]
            cur_min = 0

            for _, _, _, t_idx in q:
                rank, req_min, dl_min, dur_min, loc = self._ticket_meta[t_idx]

                if not self._compat_matrix[t_idx][tech_idx]:
                    violations_count += 1
                    total_penalty += 50000.0

                travel = self.distance_matrix.get_travel_time(cur_loc, loc)
                arrival = cur_min + travel
                start_work = arrival if arrival >= req_min else req_min
                finish_work = start_work + dur_min
                lateness = finish_work - dl_min if finish_work > dl_min else 0

                if lateness > 0:
                    violations_count += 1
                    total_penalty += 5000.0 + (lateness * rank * 10.0)

                total_penalty += (lateness * rank * 2.0) + (travel * 0.5)
                total_travel += travel
                workloads[tech_idx] += dur_min + travel
                cur_loc = loc
                cur_min = finish_work

            if workloads[tech_idx] > self._tech_max_work[tech_idx]:
                excess = workloads[tech_idx] - self._tech_max_work[tech_idx]
                violations_count += 1
                total_penalty += 20000.0 + (excess * 50.0)

            if cur_min > makespan:
                makespan = cur_min

        if self.tech_count > 1:
            workload_variance = max(workloads) - min(workloads)
            total_penalty += workload_variance * 0.1

        cost = total_penalty + (total_travel * 0.2) + (makespan * 0.1)
        return cost, violations_count, workloads

    def _evaluate_fitness(self, chrom: Chromosome) -> None:
        cost, vcount, _ = self._evaluate_cost_fast(chrom.genes)
        chrom.cost = cost
        chrom.violations_count = vcount
        chrom.fitness = 100000.0 / (1.0 + cost)

    def _decode_chromosome(self, chrom: Chromosome) -> ScheduleSolution:
        """Dekode lengkap ke objek ScheduleSolution untuk laporan hasil akhir."""
        tech_queues: Dict[int, List[Tuple[int, MaintenanceTicket, float]]] = {
            i: [] for i in range(self.tech_count)
        }
        for t_idx, (tech_idx, weight) in enumerate(chrom.genes):
            tech_queues[tech_idx].append((t_idx, self.tickets[t_idx], weight))

        for tech_idx in tech_queues:
            tech_queues[tech_idx].sort(
                key=lambda item: (
                    -item[1].urgency.priority_rank,
                    -item[2],
                    item[1].request_time,
                    item[1].ticket_id,
                )
            )

        assignments: List[TaskAssignment] = []
        total_travel_minutes = 0
        total_lateness_minutes = 0
        total_penalty = 0.0
        makespan = 0.0
        tech_workloads: Dict[str, int] = {tech.tech_id: 0 for tech in self.technicians}
        violations: List[str] = []

        for tech_idx, queue in tech_queues.items():
            tech = self.technicians[tech_idx]
            current_location = tech.base_location
            current_time = self.base_start

            for t_idx, ticket, _ in queue:
                if not ticket.is_compatible_technician(tech):
                    violations.append(
                        f"Kualifikasi Ilegal: {ticket.ticket_id} ({ticket.facility}) -> {tech.name}"
                    )
                    total_penalty += 50000.0

                travel_time = self.distance_matrix.get_travel_time(current_location, ticket.location)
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
                    violations.append(f"SLA Overrun: {ticket.ticket_id} telat {lateness} mnt.")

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
                tech_workloads[tech.tech_id] += ticket.estimated_duration_minutes + travel_time

                current_location = ticket.location
                current_time = finish_work_time

            if tech_workloads[tech.tech_id] > tech.max_work_minutes:
                violations.append(
                    f"Kapasitas Shift Terlampaui: {tech.name} ({tech_workloads[tech.tech_id]} > {tech.max_work_minutes} mnt)."
                )
                total_penalty += 20000.0

            duration_since_base = (current_time - self.base_start).total_seconds() / 60
            if duration_since_base > makespan:
                makespan = duration_since_base

        workloads = list(tech_workloads.values())
        if len(workloads) > 1:
            total_penalty += (max(workloads) - min(workloads)) * 0.1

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
            algorithm_name="Genetic Algorithm (Elitist + Memetic GA)",
            computation_time_ms=0.0,
            explored_states_or_generations=self.generations,
        )

    def _select_parent(self, population: List[Chromosome]) -> Chromosome:
        tournament = self._rng.sample(population, self.tournament_size)
        return max(tournament, key=lambda c: c.fitness)

    def _crossover(self, parent1: Chromosome, parent2: Chromosome) -> Tuple[Chromosome, Chromosome]:
        if self._rng.random() > self.crossover_rate or self.ticket_count <= 2:
            return Chromosome(genes=list(parent1.genes)), Chromosome(genes=list(parent2.genes))

        pt1 = self._rng.randint(0, self.ticket_count - 2)
        pt2 = self._rng.randint(pt1 + 1, self.ticket_count - 1)
        c1_genes = parent1.genes[:pt1] + parent2.genes[pt1:pt2] + parent1.genes[pt2:]
        c2_genes = parent2.genes[:pt1] + parent1.genes[pt1:pt2] + parent2.genes[pt2:]
        return Chromosome(genes=c1_genes), Chromosome(genes=c2_genes)

    def _mutate(self, chrom: Chromosome) -> None:
        for t_idx in range(self.ticket_count):
            if self._rng.random() < self.mutation_rate:
                tech_idx, weight = chrom.genes[t_idx]
                if self._rng.random() < 0.65:
                    valid_pool = self.valid_tech_indices[t_idx]
                    if len(valid_pool) > 1:
                        new_tech = self._rng.choice([idx for idx in valid_pool if idx != tech_idx])
                        chrom.genes[t_idx] = (new_tech, weight)
                else:
                    new_weight = weight + self._rng.uniform(-45.0, 45.0)
                    chrom.genes[t_idx] = (tech_idx, new_weight)

    def _local_improve(self, chrom: Chromosome, trials: int = 8) -> None:
        """Memetic local search: perbaikan rute acak + offload beban dari teknisi bottleneck."""
        if self.ticket_count == 0 or self.tech_count <= 1:
            return

        # 1. Targeted repair: identifikasi teknisi yang melampaui/mendekati batas shift secara eksak
        _, _, exact_workloads = self._evaluate_cost_fast(chrom.genes)
        tech_tickets: List[List[int]] = [[] for _ in range(self.tech_count)]
        for t_idx, (tech_idx, _) in enumerate(chrom.genes):
            tech_tickets[tech_idx].append(t_idx)

        overloaded = sorted(
            range(self.tech_count),
            key=lambda idx: exact_workloads[idx] - self._tech_max_work[idx],
            reverse=True,
        )
        for heaviest_tech in overloaded[:3]:
            if exact_workloads[heaviest_tech] <= self._tech_max_work[heaviest_tech] and chrom.violations_count == 0:
                break
            for t_idx in tech_tickets[heaviest_tech]:
                valid_pool = [idx for idx in self.valid_tech_indices[t_idx] if idx != heaviest_tech]
                if not valid_pool:
                    continue
                cand_tech = min(valid_pool, key=lambda idx: exact_workloads[idx])
                old_tech, old_w = chrom.genes[t_idx]
                chrom.genes[t_idx] = (cand_tech, old_w)
                new_cost, new_v, new_wl = self._evaluate_cost_fast(chrom.genes)
                if new_cost < chrom.cost:
                    chrom.cost = new_cost
                    chrom.violations_count = new_v
                    chrom.fitness = 100000.0 / (1.0 + new_cost)
                    exact_workloads = new_wl
                    if new_v == 0:
                        break
                else:
                    chrom.genes[t_idx] = (old_tech, old_w)

        # 1b. Jika masih ada pelanggaran, pulihkan urutan FIFO & relokasi/tukar tiket terarah
        if chrom.violations_count > 0:
            # Pulihkan bobot FIFO murni (-req_min) bila memperbaiki pelanggaran/biaya
            saved_genes = list(chrom.genes)
            for t_idx in range(self.ticket_count):
                tech_idx, _ = chrom.genes[t_idx]
                chrom.genes[t_idx] = (tech_idx, -float(self._ticket_meta[t_idx][1]))
            fifo_cost, fifo_v, _ = self._evaluate_cost_fast(chrom.genes)
            if fifo_v < chrom.violations_count or (fifo_v == chrom.violations_count and fifo_cost < chrom.cost):
                chrom.cost = fifo_cost
                chrom.violations_count = fifo_v
                chrom.fitness = 100000.0 / (1.0 + fifo_cost)
            else:
                chrom.genes = saved_genes

        if chrom.violations_count > 0:
            target_tickets = sorted(
                range(self.ticket_count),
                key=lambda idx: (-self._ticket_meta[idx][0], self._ticket_meta[idx][1]),
            )
            for t_idx in target_tickets:
                old_tech, old_w = chrom.genes[t_idx]
                fifo_w = -float(self._ticket_meta[t_idx][1])
                best_gene = (old_tech, old_w)
                best_cost = chrom.cost
                best_v = chrom.violations_count
                for cand_tech in self.valid_tech_indices[t_idx]:
                    for cand_w in (old_w, fifo_w):
                        chrom.genes[t_idx] = (cand_tech, cand_w)
                        new_cost, new_v, _ = self._evaluate_cost_fast(chrom.genes)
                        if (new_v, new_cost) < (best_v, best_cost):
                            best_cost = new_cost
                            best_v = new_v
                            best_gene = (cand_tech, cand_w)
                chrom.genes[t_idx] = best_gene
                chrom.cost = best_cost
                chrom.violations_count = best_v
                chrom.fitness = 100000.0 / (1.0 + best_cost)
                if chrom.violations_count == 0:
                    break

        # 1c. Jika tetap ada pelanggaran, coba tukar pasangan tiket antar teknisi kompatibel
        if chrom.violations_count > 0:
            for t_a in range(self.ticket_count):
                if chrom.violations_count == 0:
                    break
                tech_a, w_a = chrom.genes[t_a]
                for t_b in range(t_a + 1, self.ticket_count):
                    tech_b, w_b = chrom.genes[t_b]
                    if tech_a == tech_b:
                        continue
                    if not (self._compat_matrix[t_a][tech_b] and self._compat_matrix[t_b][tech_a]):
                        continue
                    chrom.genes[t_a] = (tech_b, -float(self._ticket_meta[t_a][1]))
                    chrom.genes[t_b] = (tech_a, -float(self._ticket_meta[t_b][1]))
                    new_cost, new_v, _ = self._evaluate_cost_fast(chrom.genes)
                    if (new_v, new_cost) < (chrom.violations_count, chrom.cost):
                        chrom.cost = new_cost
                        chrom.violations_count = new_v
                        chrom.fitness = 100000.0 / (1.0 + new_cost)
                        tech_a, w_a = chrom.genes[t_a]
                        if chrom.violations_count == 0:
                            break
                    else:
                        chrom.genes[t_a] = (tech_a, w_a)
                        chrom.genes[t_b] = (tech_b, w_b)

        # 2. Eksplorasi lokal acak untuk penyempurnaan rute/biaya
        for _ in range(trials):
            t_idx = self._rng.randrange(self.ticket_count)
            valid_pool = self.valid_tech_indices[t_idx]
            if len(valid_pool) <= 1:
                continue
            old_tech, old_w = chrom.genes[t_idx]
            cand_tech = self._rng.choice([idx for idx in valid_pool if idx != old_tech])
            chrom.genes[t_idx] = (cand_tech, old_w)
            new_cost, new_v, _ = self._evaluate_cost_fast(chrom.genes)
            if new_cost < chrom.cost:
                chrom.cost = new_cost
                chrom.violations_count = new_v
                chrom.fitness = 100000.0 / (1.0 + new_cost)
            else:
                chrom.genes[t_idx] = (old_tech, old_w)

    def solve(self) -> ScheduleSolution:
        start_time = time.perf_counter()
        population = self._initialize_population()
        self.convergence_history = []
        best_individual = copy.deepcopy(max(population, key=lambda c: c.fitness))

        for gen in range(self.generations):
            population.sort(key=lambda c: c.fitness, reverse=True)
            current_best = population[0]

            if current_best.fitness > best_individual.fitness:
                best_individual = copy.deepcopy(current_best)

            # Memetic local search ringan pada elit terbaik setiap 5 generasi (atau akhir evolusi jika masih ada pelanggaran)
            if gen % 5 == 0 or (gen == self.generations - 1 and best_individual.violations_count > 0):
                self._local_improve(best_individual, trials=min(12, max(4, self.ticket_count // 3)))
                if best_individual.fitness > current_best.fitness:
                    population[0] = copy.deepcopy(best_individual)
                    current_best = population[0]

            avg_fitness = sum(c.fitness for c in population) / len(population)
            self.convergence_history.append({
                "generation": gen + 1,
                "best_fitness": best_individual.fitness,
                "best_cost": best_individual.cost,
                "avg_fitness": avg_fitness,
                "violations_count": best_individual.violations_count,
            })

            new_pop: List[Chromosome] = [
                Chromosome(
                    genes=list(population[e].genes),
                    fitness=population[e].fitness,
                    cost=population[e].cost,
                    violations_count=population[e].violations_count,
                )
                for e in range(self.elite_count)
            ]

            while len(new_pop) < self.population_size:
                p1 = self._select_parent(population)
                p2 = self._select_parent(population)
                c1, c2 = self._crossover(p1, p2)
                self._mutate(c1)
                self._mutate(c2)
                self._evaluate_fitness(c1)
                self._evaluate_fitness(c2)
                new_pop.append(c1)
                if len(new_pop) < self.population_size:
                    new_pop.append(c2)

            population = new_pop

        elapsed_ms = (time.perf_counter() - start_time) * 1000
        final_schedule = self._decode_chromosome(best_individual)
        final_schedule.computation_time_ms = elapsed_ms
        final_schedule.explored_states_or_generations = self.generations
        return final_schedule
