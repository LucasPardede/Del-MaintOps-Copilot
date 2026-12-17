"""
Del-MaintOps Copilot - Navigation & Routing Engine (UCS & A*)
------------------------------------------------------------
Modul ini mengimplementasikan dua tingkat formulasi ruang keadaan:
1. S_nav (Point-to-Point Campus Navigation):
   - Uniform Cost Search (UCS) berbasis min-heap heapq.
   - A* Search dengan fungsi heuristik admissible & konsisten.
   - Precomputed Campus Distance Matrix untuk komputasi jarak O(1) pada solver CSP/GA.
2. S_dispatch (Multi-Ticket Priority Dispatch):
   - State s = (lokasi, R_tiket_tersisa, waktu_kumulatif)
   - Aksi disjoint: Move(l') vs Service(t)
   - multi_ticket_ucs & multi_ticket_a_star dengan heuristik admissible.
"""

from __future__ import annotations

import heapq
import itertools
from collections import deque
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from navigation.graph import FITE_UNIFIED_GRAPH


def _reconstruct_path(came_from: Dict[str, str], start: str, goal: str) -> List[str]:
    """Rekonstruksi jalur dari titik awal ke tujuan."""
    path = [goal]
    while path[-1] != start:
        path.append(came_from[path[-1]])
    path.reverse()
    return path


# ---------------------------------------------------------------------------
# 1. Model S_nav: Point-to-Point Navigation (UCS & A*)
# ---------------------------------------------------------------------------

def uniform_cost_search(
    graph: Dict[str, List[Tuple[str, int]]],
    start: str,
    goal: str,
) -> Tuple[Optional[List[str]], float]:
    """Mengembalikan (path, total_cost) rute termurah dari start ke goal menggunakan UCS."""
    if start not in graph or goal not in graph:
        return None, float("inf")
    if start == goal:
        return [start], 0.0

    frontier: List[Tuple[int, int, str]] = [(0, 0, start)]
    counter = itertools.count(1)
    came_from: Dict[str, str] = {}
    best_cost: Dict[str, int] = {start: 0}
    visited: Set[str] = set()

    while frontier:
        cost, _, node = heapq.heappop(frontier)
        if node in visited:
            continue
        visited.add(node)

        if node == goal:
            return _reconstruct_path(came_from, start, goal), float(cost)

        for neighbor, weight in graph.get(node, []):
            new_cost = cost + weight
            if neighbor not in best_cost or new_cost < best_cost[neighbor]:
                best_cost[neighbor] = new_cost
                came_from[neighbor] = node
                heapq.heappush(frontier, (new_cost, next(counter), neighbor))

    return None, float("inf")


# Alias shortest_path_dijkstra untuk kompatibilitas
shortest_path_dijkstra = uniform_cost_search


def _min_edge_lower_bound(graph: Dict[str, List[Tuple[str, int]]]) -> int:
    """Bobot edge minimum di seluruh graf (basis batas bawah heuristik)."""
    weights = [w for edges in graph.values() for _, w in edges]
    return min(weights) if weights else 0


def _bfs_hop_count(graph: Dict[str, List[Tuple[str, int]]], goal: str) -> Dict[str, int]:
    """Hitung jumlah hop minimum dari setiap simpul menuju goal (BFS mundur)."""
    hops = {goal: 0}
    queue = deque([goal])
    while queue:
        current = queue.popleft()
        for neighbor, _ in graph.get(current, []):
            if neighbor not in hops:
                hops[neighbor] = hops[current] + 1
                queue.append(neighbor)
    return hops


def heuristic(
    graph: Dict[str, List[Tuple[str, int]]],
    node: str,
    goal: str,
    hop_estimate: Dict[str, int],
    min_edge: Optional[int] = None,
) -> int:
    """h(node) = minimum hop ke goal x bobot edge minimum graf.

    Karena bobot edge minimum <= bobot edge riil manapun di graf,
    h(node) memenuhi konsistensi h(u) <= w(u,v) + h(v) dan admissibility h(u) <= h*(u).
    """
    edge_lb = _min_edge_lower_bound(graph) if min_edge is None else min_edge
    return hop_estimate.get(node, 0) * max(0, edge_lb)


def a_star_search(
    graph: Dict[str, List[Tuple[str, int]]],
    start: str,
    goal: str,
) -> Tuple[Optional[List[str]], float]:
    """Mengembalikan (path, total_cost) rute termurah dari start ke goal menggunakan A*."""
    if start not in graph or goal not in graph:
        return None, float("inf")
    if start == goal:
        return [start], 0.0

    hop_estimate = _bfs_hop_count(graph, goal)
    if start not in hop_estimate:
        return None, float("inf")
    min_edge = max(0, _min_edge_lower_bound(graph))
    counter = itertools.count(1)
    frontier: List[Tuple[int, int, int, str]] = [
        (hop_estimate.get(start, 0) * min_edge, 0, 0, start)
    ]
    came_from: Dict[str, str] = {}
    best_cost: Dict[str, int] = {start: 0}
    visited: Set[str] = set()

    while frontier:
        _, cost, _, node = heapq.heappop(frontier)
        if node in visited:
            continue
        visited.add(node)

        if node == goal:
            return _reconstruct_path(came_from, start, goal), float(cost)

        for neighbor, weight in graph.get(node, []):
            new_cost = cost + weight
            if neighbor not in best_cost or new_cost < best_cost[neighbor]:
                best_cost[neighbor] = new_cost
                came_from[neighbor] = node
                priority = new_cost + (hop_estimate.get(neighbor, 0) * min_edge)
                heapq.heappush(frontier, (priority, new_cost, next(counter), neighbor))

    return None, float("inf")


# ---------------------------------------------------------------------------
# 2. Precomputed Distance Matrix untuk Solvers
# ---------------------------------------------------------------------------

class CampusDistanceMatrix:
    """Tabel pencarian jarak precomputed O(1) untuk optimasi kecepatan solver."""

    def __init__(self, topology: Dict[str, List[Tuple[str, int]]] = FITE_UNIFIED_GRAPH) -> None:
        self.topology = topology
        self.matrix: Dict[Tuple[str, str], int] = {}
        self._precompute()

    def _precompute(self) -> None:
        nodes = list(self.topology.keys())
        for u in nodes:
            for v in nodes:
                if u == v:
                    self.matrix[(u, v)] = 0
                elif (v, u) in self.matrix:
                    self.matrix[(u, v)] = self.matrix[(v, u)]
                else:
                    _, cost = uniform_cost_search(self.topology, u, v)
                    self.matrix[(u, v)] = int(cost) if cost != float("inf") else 10

    def get_travel_time(self, origin: str, destination: str) -> int:
        """Mengembalikan waktu tempuh dalam menit."""
        if origin == destination:
            return 0
        if (origin, destination) in self.matrix:
            return self.matrix[(origin, destination)]
        _, cost = uniform_cost_search(self.topology, origin, destination)
        c = int(cost) if cost != float("inf") else 5
        self.matrix[(origin, destination)] = c
        return c


GLOBAL_DISTANCE_MATRIX = CampusDistanceMatrix()


# ---------------------------------------------------------------------------
# 3. Model S_dispatch: Multi-Ticket Priority Dispatch (State: (loc, R, tau))
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DispatchTicketSpec:
    """Spesifikasi ringkas satu tiket untuk pencarian ruang keadaan multi-tiket."""
    ticket_id: str
    location: str
    priority_rank: int
    duration_minutes: int
    sla_minutes: int
    penalty_weight: float = 2.0


def _dispatch_heuristic(
    location: str,
    remaining_ids: FrozenSet[str],
    specs: Dict[str, DispatchTicketSpec],
    distance_matrix: CampusDistanceMatrix,
) -> float:
    """Heuristik admissible untuk S_dispatch:
    h(l, R, tau) = sum_{t in R} d(t) + max_{t in R} dist(l, loc(t))
    Tidak pernah melebihi sisa waktu perbaikan + sisa waktu tempuh minimum ke tiket terjauh.
    """
    if not remaining_ids:
        return 0.0
    total_service = sum(specs[tid].duration_minutes for tid in remaining_ids)
    max_dist = max(
        distance_matrix.get_travel_time(location, specs[tid].location)
        for tid in remaining_ids
    )
    return float(total_service + max_dist)


def multi_ticket_dispatch_search(
    graph: Dict[str, List[Tuple[str, int]]],
    start_location: str,
    tickets: Sequence[DispatchTicketSpec],
    *,
    use_a_star: bool = True,
    distance_matrix: CampusDistanceMatrix = GLOBAL_DISTANCE_MATRIX,
) -> Tuple[Optional[List[str]], float, int]:
    """Pencarian UCS/A* pada ruang keadaan S_dispatch = (lokasi, R_tersisa, tau).

    Aksi terpisah (disjoint):
    - Move(loc'): berpindah tanpa menyelesaikan tiket, biaya = w(loc, loc'), tau += w.
    - Service(t): menyelesaikan tiket t berprioritas tertinggi di lokasi saat ini,
      biaya = d(t) + penalty_weight * max(0, (tau + d(t)) - sla(t)).

    Returns:
        (daftar_aksi, total_biaya, jumlah_state_dieksplorasi)
    """
    specs: Dict[str, DispatchTicketSpec] = {t.ticket_id: t for t in tickets}
    if not specs:
        return [], 0.0, 1

    # Validasi keterjangkauan seluruh lokasi tiket agar tidak terjadi infinite loop siklus graf
    if start_location not in graph:
        return None, float("inf"), 1
    reachable = _bfs_hop_count(graph, start_location)
    if any(spec.location not in reachable for spec in specs.values()):
        return None, float("inf"), 1

    # State: (location, remaining_frozenset, elapsed_minutes)
    initial_remaining = frozenset(specs.keys())
    start_state = (start_location, initial_remaining, 0)

    def h_val(loc: str, rem: FrozenSet[str]) -> float:
        return _dispatch_heuristic(loc, rem, specs, distance_matrix) if use_a_star else 0.0

    counter = itertools.count(1)
    frontier: List[Tuple[float, float, int, Tuple[str, FrozenSet[str], int]]] = [
        (h_val(start_location, initial_remaining), 0.0, 0, start_state)
    ]
    came_from: Dict[Tuple[str, FrozenSet[str], int], Tuple[Optional[Tuple[str, FrozenSet[str], int]], str]] = {
        start_state: (None, "")
    }
    best_cost: Dict[Tuple[str, FrozenSet[str], int], float] = {start_state: 0.0}
    # Pareto-dominance frontier per (loc, remaining): list of (tau, g_cost)
    pareto_frontier: Dict[Tuple[str, FrozenSet[str]], List[Tuple[int, float]]] = {}
    explored = 0

    def _is_dominated(loc: str, rem: FrozenSet[str], tau: int, g_val: float) -> bool:
        for p_tau, p_g in pareto_frontier.get((loc, rem), ()):
            if p_tau <= tau and p_g <= g_val:
                return True
        return False

    while frontier:
        _, g_cost, _, state = heapq.heappop(frontier)
        if g_cost > best_cost.get(state, float("inf")):
            continue
        loc, remaining, tau = state
        if _is_dominated(loc, remaining, tau, g_cost):
            continue
        pareto_frontier.setdefault((loc, remaining), []).append((tau, g_cost))
        explored += 1

        if not remaining:
            actions: List[str] = []
            cur: Optional[Tuple[str, FrozenSet[str], int]] = state
            while cur is not None:
                prev, act = came_from[cur]
                if act:
                    actions.append(act)
                cur = prev
            actions.reverse()
            return actions, g_cost, explored

        # Aksi 1: Service(t) bila berada di lokasi tiket & memenuhi hierarki prioritas tertinggi di R
        max_rank = max(specs[tid].priority_rank for tid in remaining)
        serviced_here = False
        for tid in sorted(remaining):
            spec = specs[tid]
            if spec.location == loc and spec.priority_rank == max_rank:
                serviced_here = True
                new_tau = tau + spec.duration_minutes
                lateness = max(0, new_tau - spec.sla_minutes)
                step_cost = float(spec.duration_minutes) + spec.penalty_weight * float(lateness)
                new_rem = remaining - {tid}
                nxt = (loc, new_rem, new_tau)
                new_g = g_cost + step_cost
                if not _is_dominated(loc, new_rem, new_tau, new_g) and new_g < best_cost.get(nxt, float("inf")):
                    best_cost[nxt] = new_g
                    came_from[nxt] = (state, f"Service({tid} @ {loc}, t={new_tau}m)")
                    heapq.heappush(frontier, (new_g + h_val(loc, new_rem), new_g, next(counter), nxt))

        # Jika ada tiket yang siap diservis di lokasi ini pada prioritas tertinggi,
        # tidak perlu menunda dengan Move menjauh sebelum menyervisnya (pruning dominansi).
        if not serviced_here:
            for neighbor, weight in graph.get(loc, []):
                new_tau = tau + weight
                nxt = (neighbor, remaining, new_tau)
                new_g = g_cost + float(weight)
                if not _is_dominated(neighbor, remaining, new_tau, new_g) and new_g < best_cost.get(nxt, float("inf")):
                    best_cost[nxt] = new_g
                    came_from[nxt] = (state, f"Move({loc} -> {neighbor}, +{weight}m)")
                    heapq.heappush(frontier, (new_g + h_val(neighbor, remaining), new_g, next(counter), nxt))

    return None, float("inf"), explored
