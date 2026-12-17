"""
Test Suite 01: Baseline Search & Priority Queue (Milestone 1 Core)
------------------------------------------------------------------
Memvalidasi:
- PriorityTicketQueue dengan min-heap heapq & FIFO tie-breaker
- Uniform Cost Search (UCS) pada graf FITE (S_nav)
- A* Search dengan heuristik admissible & konsisten (S_nav)
- Multi-Ticket Priority Dispatch (S_dispatch) dengan state (loc, R, tau)
- Simetri graf tak-berarah FITE_UNIFIED_GRAPH
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.models import PriorityTicketQueue, Ticket
from navigation.graph import FITE_UNIFIED_GRAPH
from navigation.router import (
    DispatchTicketSpec,
    a_star_search,
    multi_ticket_dispatch_search,
    uniform_cost_search,
)


def test_priority_queue_ordering():
    q = PriorityTicketQueue()
    q.push("T1", "Saung", "Kursi retak", "rendah")
    q.push("T2", "Lab Jaringan", "LAN mati", "kritis")
    q.push("T3", "Idea Hub", "AC tidak dingin", "sedang")
    q.push("T4", "Kelas 711", "Proyektor mati", "tinggi")

    order = [t.urgency for t in q.as_sorted_list()]
    assert order == ["kritis", "tinggi", "sedang", "rendah"]


def test_priority_queue_empty_and_invalid_urgency():
    q = PriorityTicketQueue()
    assert q.pop() is None
    assert len(q) == 0
    with pytest.raises(ValueError):
        q.push("T1", "Saung", "Kursi rusak", "urgensi_tidak_valid")


def test_ucs_and_a_star_optimality():
    start = "Posko Teknisi"
    goal = "Lab Jaringan"
    ucs_path, ucs_cost = uniform_cost_search(FITE_UNIFIED_GRAPH, start, goal)
    astar_path, astar_cost = a_star_search(FITE_UNIFIED_GRAPH, start, goal)

    assert ucs_cost == astar_cost == 5.0
    assert ucs_path == ["Posko Teknisi", "Lab RPL", "Lab Jaringan"]
    assert astar_path is not None
    assert ucs_path[0] == astar_path[0] == start
    assert ucs_path[-1] == astar_path[-1] == goal


def test_ucs_start_equals_goal_and_unreachable():
    path, cost = uniform_cost_search(FITE_UNIFIED_GRAPH, "Posko Teknisi", "Posko Teknisi")
    assert path == ["Posko Teknisi"] and cost == 0.0

    bad_path, bad_cost = uniform_cost_search(FITE_UNIFIED_GRAPH, "Posko Teknisi", "Lokasi Tidak Ada")
    assert bad_path is None and bad_cost == float("inf")

    same_bad_path, same_bad_cost = uniform_cost_search(FITE_UNIFIED_GRAPH, "Lokasi Tidak Ada", "Lokasi Tidak Ada")
    assert same_bad_path is None and same_bad_cost == float("inf")

    astar_bad_path, astar_bad_cost = a_star_search(FITE_UNIFIED_GRAPH, "Lokasi Tidak Ada", "Lokasi Tidak Ada")
    assert astar_bad_path is None and astar_bad_cost == float("inf")


def test_a_star_matches_ucs_cost_on_all_reachable_pairs():
    for goal in FITE_UNIFIED_GRAPH:
        _, ucs_cost = uniform_cost_search(FITE_UNIFIED_GRAPH, "Posko Teknisi", goal)
        astar_path, astar_cost = a_star_search(FITE_UNIFIED_GRAPH, "Posko Teknisi", goal)
        assert ucs_cost == astar_cost, f"Biaya UCS vs A* berbeda untuk goal={goal}"
        assert astar_path is not None
        for a, b in zip(astar_path, astar_path[1:]):
            neighbors = [n for n, _ in FITE_UNIFIED_GRAPH[a]]
            assert b in neighbors


def test_graph_is_symmetric_undirected():
    for node, edges in FITE_UNIFIED_GRAPH.items():
        for neighbor, weight in edges:
            reverse_edges = dict(FITE_UNIFIED_GRAPH.get(neighbor, []))
            assert node in reverse_edges, f"Graf tidak simetris: {node} <-> {neighbor}"
            assert reverse_edges[node] == weight


def test_multi_ticket_dispatch_ucs_equals_a_star_and_respects_priority():
    specs = [
        DispatchTicketSpec("TK-HIGH", "Kelas 711", priority_rank=3, duration_minutes=30, sla_minutes=120),
        DispatchTicketSpec("TK-LOW", "Lab RPL", priority_rank=1, duration_minutes=20, sla_minutes=4320),
    ]
    ucs_acts, ucs_cost, ucs_exp = multi_ticket_dispatch_search(
        FITE_UNIFIED_GRAPH, "Posko Teknisi", specs, use_a_star=False
    )
    astar_acts, astar_cost, astar_exp = multi_ticket_dispatch_search(
        FITE_UNIFIED_GRAPH, "Posko Teknisi", specs, use_a_star=True
    )
    assert ucs_acts is not None and astar_acts is not None
    assert ucs_cost == astar_cost
    assert astar_exp <= ucs_exp

    service_actions = [a for a in astar_acts if a.startswith("Service(")]
    assert service_actions[0].startswith("Service(TK-HIGH")
    assert service_actions[1].startswith("Service(TK-LOW")


def test_multi_ticket_dispatch_unreachable_terminates_cleanly():
    specs = [
        DispatchTicketSpec("TK-BAD", "Gedung Asing", priority_rank=3, duration_minutes=20, sla_minutes=120),
    ]
    acts, cost, explored = multi_ticket_dispatch_search(
        FITE_UNIFIED_GRAPH, "Posko Teknisi", specs, use_a_star=True
    )
    assert acts is None and cost == float("inf") and explored == 1
