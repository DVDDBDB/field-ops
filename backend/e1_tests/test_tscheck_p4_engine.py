"""Phase 4 optimiser correctness with injected matrices (pure engine, no Google, no HTTP)."""
import itertools
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services import optimizer, routing  # noqa: E402
from services.optimizer import Stop  # noqa: E402


def mat(rng, n):
    pts = [(rng.uniform(0, 25), rng.uniform(0, 25)) for _ in range(n + 1)]
    dist = [[math.dist(a, b) * 1000 for b in pts] for a in pts]
    dur = [[d / 1000 / 30 * 3600 for d in row] for row in dist]
    return dur, dist


def plen(order, m):
    t, p = 0.0, 0
    for i in order:
        t += m[p][i + 1]; p = i + 1
    return t


def test_modes_produce_different_valid_orders():
    # distance favours route A, duration favours route B (highway vs city)
    n = 4
    dist = [[0, 1000, 9000, 2000, 9500], [1000, 0, 1500, 9000, 9000], [9000, 1500, 0, 9000, 1200],
            [2000, 9000, 9000, 0, 1000], [9500, 9000, 1200, 1000, 0]]
    dur = [[0, 1800, 300, 1800, 300], [1800, 0, 1800, 300, 1800], [300, 1800, 0, 1800, 300],
           [1800, 300, 1800, 0, 1800], [300, 1800, 300, 1800, 0]]
    stops = [Stop(f"s{i}", f"C{i}", 15) for i in range(n)]
    orders = {m: optimizer.optimise(stops, dur, dist, 540, 1140, m) for m in ("shortest", "fastest", "balanced")}
    for o in orders.values():
        assert sorted(o) == list(range(n))
    assert orders["shortest"] != orders["fastest"], orders
    assert plen(orders["shortest"], dist) <= plen(orders["fastest"], dist)
    assert plen(orders["fastest"], dur) <= plen(orders["shortest"], dur)


def test_fixed_never_moved_and_urgent_early():
    rng = random.Random(7)
    for _ in range(15):
        n = rng.randint(5, 8)
        dur, dist = mat(rng, n)
        stops = [Stop(f"s{i}", f"C{i}", 20, fixed_start=720 if i == 0 else None,
                      priority="urgent" if i == 1 else "medium") for i in range(n)]
        for mode in ("shortest", "fastest", "balanced"):
            o = optimizer.optimise(stops, dur, dist, 540, 1140, mode)
            sim = optimizer.simulate(o, stops, dur, dist, 540, 1140)
            for i, row in zip(o, sim["rows"]):
                if i == 0:
                    assert abs(row["start_min"] - 720) < 1e-6
    # Urgent with equal geometry goes first
    dur = [[0 if a == b else 600 for b in range(5)] for a in range(5)]
    stops = [Stop(f"s{i}", f"C{i}", 20, priority="urgent" if i == 3 else "low") for i in range(4)]
    assert optimizer.optimise(stops, dur, dur, 540, 1140, "fastest")[0] == 3


def test_infeasible_fixed_pair_conflict():
    dist = [[0, 1000, 41000], [1000, 0, 40000], [41000, 40000, 0]]
    dur = [[0, 300, 3600], [300, 0, 3300], [3600, 3300, 0]]
    stops = [Stop("a", "tscheck Alpha", 10, fixed_start=600), Stop("b", "tscheck Beta", 10, fixed_start=615)]
    o = optimizer.optimise(stops, dur, dist, 540, 1140, "balanced")
    sim = optimizer.simulate(o, stops, dur, dist, 540, 1140)
    msgs = [c["message"] for c in sim["conflicts"]]
    assert any(m.startswith("Can't reach tscheck Beta by 10:15 (ETA ") for m in msgs), msgs


def test_within_5pct_of_brute_force_and_label():
    rng = random.Random(99)
    worst = 0
    for _ in range(15):
        n = rng.randint(3, 8)
        dur, dist = mat(rng, n)
        stops = [Stop(f"s{i}", f"C{i}", 15) for i in range(n)]
        got = plen(optimizer.optimise(stops, dur, dist, 540, None, "shortest"), dist)
        best = min(plen(list(p), dist) for p in itertools.permutations(range(n)))
        worst = max(worst, (got - best) / best * 100)
    assert worst <= 5.0, worst
    if not os.environ.get("GOOGLE_ROUTE_OPTIMIZATION_SA_JSON"):
        assert routing.optimizer_label() == "Optimised by FieldPilot engine"
