"""Phase 4 engine tests with injected matrices (no Google calls).

Q-25: optimised plans never move a Fixed start time (20 synthetic plans).
Q-26: Shortest mode vs brute-force optimum, 20 random instances of <= 8 stops, no time windows.
Run: cd /app/backend && python -m pytest tests/test_fieldpilot_phase4_engine.py -q -s
"""
import asyncio
import itertools
import math
import os
import random
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import ai_plan, optimizer, routing  # noqa: E402
from services.optimizer import Stop  # noqa: E402


def random_matrix(rng: random.Random, n: int):
    pts = [(rng.uniform(0, 30), rng.uniform(0, 30)) for _ in range(n + 1)]  # km grid
    dist = [[math.dist(a, b) * 1000 * rng.uniform(1.15, 1.35) if a != b else 0 for b in pts] for a in pts]
    dur = [[d / 1000 / 25 * 3600 for d in row] for row in dist]  # ~25 km/h city speed
    return dur, dist


def path_len(order, dist):
    total, prev = 0.0, 0
    for i in order:
        total += dist[prev][i + 1]
        prev = i + 1
    return total


def test_q26_optimality_vs_brute_force():
    rng = random.Random(26)
    extras = []
    for k in range(20):
        n = rng.randint(4, 8)
        dur, dist = random_matrix(rng, n)
        stops = [Stop(id=f"s{i}", name=f"C{i}", service_min=20) for i in range(n)]
        got = optimizer.optimise(stops, dur, dist, 540, None, "shortest")
        best = min(path_len(list(p), dist) for p in itertools.permutations(range(n)))
        extras.append((path_len(got, dist) - best) / best * 100)
    print(f"\nQ-26: mean extra {sum(extras) / len(extras):.3f}%, max extra {max(extras):.3f}%, optimal in {sum(e < 1e-6 for e in extras)}/20")
    assert max(extras) <= 5.0
    assert sum(extras) / len(extras) <= 1.0


def test_q25_fixed_times_never_move():
    rng = random.Random(25)
    moved = 0
    for k in range(20):
        n = rng.randint(5, 10)
        dur, dist = random_matrix(rng, n)
        dur = [[d * 25 / 40 for d in row] for row in dur]  # ~40 km/h so every plan is feasible within the day
        fixed_idx = rng.sample(range(n), rng.randint(1, 2))
        stops = []
        for i in range(n):
            fixed = 720 + 240 * fixed_idx.index(i) if i in fixed_idx else None  # 12:00 and 16:00
            stops.append(Stop(id=f"s{i}", name=f"C{i}", service_min=20, fixed_start=fixed, priority=rng.choice(["urgent", "high", "medium", "low"])))
        for mode in ("shortest", "fastest", "balanced"):
            order = optimizer.optimise(stops, dur, dist, 480, 1260, mode)
            sim = optimizer.simulate(order, stops, dur, dist, 480, 1260)
            for i, row in zip(order, sim["rows"]):
                if stops[i].fixed_start is not None and abs(row["start_min"] - stops[i].fixed_start) > 1e-6:
                    moved += 1
    print(f"\nQ-25: Fixed start times moved: {moved} (20 plans x 3 modes)")
    assert moved == 0


def test_conflict_message_when_infeasible():
    # two Fixed meetings 40 km apart, 15 minutes apart
    dist = [[0, 1000, 41000], [1000, 0, 40000], [41000, 40000, 0]]
    dur = [[0, 300, 3600], [300, 0, 3300], [3600, 3300, 0]]
    stops = [Stop("a", "Alpha", 10, fixed_start=600), Stop("b", "Beta", 10, fixed_start=615)]
    order = optimizer.optimise(stops, dur, dist, 540, 1140, "balanced")
    sim = optimizer.simulate(order, stops, dur, dist, 540, 1140)
    assert order == [0, 1]
    assert any(c["message"].startswith("Can't reach Beta by 10:15 (ETA ") for c in sim["conflicts"])


def test_urgent_placed_early():
    rng = random.Random(7)
    dur, dist = random_matrix(rng, 6)
    stops = [Stop(f"s{i}", f"C{i}", 20, priority="urgent" if i == 5 else "medium") for i in range(6)]
    order = optimizer.optimise(stops, dur, dist, 540, 1140, "fastest")
    assert order.index(5) <= 1


def test_matrix_cache_injected_provider():
    class Fake:
        name = "fake"
        calls = 0

        async def matrix(self, points, travel_mode, depart_at):
            Fake.calls += 1
            n = len(points)
            return [[0 if i == j else 600 for j in range(n)] for i in range(n)], [[0 if i == j else 5000 for j in range(n)] for i in range(n)]

        async def polyline(self, points, travel_mode, depart_at):
            return [list(p) for p in points]

    routing.override = Fake()
    try:
        pts = [(19.0, 72.8), (19.1, 72.9)]
        at = datetime(2030, 1, 1, 5, 0, tzinfo=timezone.utc)
        asyncio.run(routing.matrix(pts, "car", at))
        asyncio.run(routing.matrix(pts, "car", at))
        assert Fake.calls == 1  # Q-31: unchanged re-optimise hits the cache
        asyncio.run(routing.matrix(pts, "two_wheeler", at))
        assert Fake.calls == 2
    finally:
        routing.override = None


def test_missing_key_raises_no_data():
    routing.override = None
    old = os.environ.pop("GOOGLE_MAPS_API_KEY", None)
    try:
        try:
            routing.provider()
            raise AssertionError("expected RouteUnavailable")
        except routing.RouteUnavailable as e:
            assert e.message == "Route data unavailable: Google Maps key not configured"
    finally:
        if old:
            os.environ["GOOGLE_MAPS_API_KEY"] = old


def test_ai_proposal_validation_drops_fixed_moves_and_out_of_scope():
    meetings = [{"_id": "m1", "timing": "fixed", "customer_id": "c1", "customer_name": "Powai Lake Clinics"},
                {"_id": "m2", "timing": "flexible", "customer_id": "c2", "customer_name": "Dadar Wholesale Mart"}]
    fus = [{"_id": "f1", "customer_id": "c3", "customer_name": "Andheri Auto Parts"}, {"_id": "f2", "customer_id": "west9", "customer_name": "West Co"}]
    raw = {"include": ["m2", "m2", "other-employee-meeting"], "move": [{"meeting_id": "m1", "start_time": "15:00"}],
           "add_follow_ups": [{"follow_up_id": "f1", "reason": "due"}, {"follow_up_id": "f2"}],
           "add_visits": [{"customer_id": "west9"}]}
    v = ai_plan.validate_proposal(raw, meetings, fus, {"c1", "c2", "c3"})
    assert v["include"] == ["m2", "m1"]  # no duplicates, Fixed always kept
    assert [a["follow_up_id"] for a in v["add_follow_ups"]] == ["f1"]
    assert any("Fixed meeting" in s for s in v["skipped"])
    assert any("outside your scope" in s for s in v["skipped"])
    assert all(s.startswith("AI suggestion skipped: ") for s in v["skipped"])


def test_explanation_number_guard():
    payload = {"totals": {"km": 23.4, "drive_min": 61}, "stops": [{"position": 1, "eta": "10:20"}]}
    allowed = ai_plan.allowed_numbers(payload)
    assert ai_plan.numbers_in("Total 23.4 km and 61 min, first ETA 10:20.") <= allowed
    assert not ai_plan.numbers_in("Saves 15 km.") <= allowed
