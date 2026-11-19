"""Phase 5 tests.

Q-33: urgent insertion never shifts a Fixed start and never hides a resulting lateness (20 injected-matrix scenarios).
Q-39: reminders are neither missed nor duplicated across 20 follow-ups (live API, shortened lead time not needed).
Q-35: AI dispatcher reasons with numbers outside the engine facts are rejected.
"""
import datetime as dt
import os
import random
import sys
import uuid

import requests
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv("/app/mobile/.env")

from services import ai_plan, optimizer  # noqa: E402
from services.dispatch import best_insertion, facts  # noqa: E402

B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = os.environ.get("DEMO_PASSWORD", "Demo@1234")


def matrix(pts, speed_kmh=30):
    import math
    n = len(pts)
    dist = [[0.0] * n for _ in range(n)]
    dur = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                km = math.dist(pts[i], pts[j]) * 1.3
                dist[i][j] = km * 1000
                dur[i][j] = km / speed_kmh * 3600
    return dur, dist


def scenario(seed):
    rng = random.Random(seed)
    n = rng.randint(3, 8)
    pts = [(rng.uniform(0, 15), rng.uniform(0, 15)) for _ in range(n + 2)]  # origin + n + urgent
    stops = []
    for i in range(n):
        fixed = rng.choice([None, None, rng.randint(10, 16) * 60])
        stops.append(optimizer.Stop(id=f"s{i}", name=f"C{i}", service_min=rng.choice([20, 30, 45]), fixed_start=fixed,
                                    priority=rng.choice(["high", "medium", "low"])))
    stops.append(optimizer.Stop(id="U", name="Urgent", service_min=30, priority="urgent"))
    dur, dist = matrix(pts)
    start = rng.randint(9, 12) * 60
    return stops, dur, dist, start


def test_q33_fixed_protected_20_scenarios():
    hidden = shifted = 0
    for seed in range(20):
        stops, dur, dist, start = scenario(seed)
        fixed_before = {s.id: s.fixed_start for s in stops}
        b = best_insertion(stops, dur, dist, start, 19 * 60, "balanced")
        assert sorted(b["order"]) == list(range(len(stops)))
        reported = {x["stop_id"] for x in b["late"]}
        prev_late = {r["id"]: r["late_min"] for r in b["prev"]["rows"]}
        for j, r in zip(b["order"], b["sim"]["rows"]):
            s = stops[j]
            if s.fixed_start is None:
                continue
            if s.fixed_start != fixed_before[s.id]:
                shifted += 1
            if r["start_min"] + 1e-6 < s.fixed_start:
                shifted += 1  # a Fixed meeting may never start before its time either
            if r["late_min"] - prev_late.get(s.id, 0) > 0.5 and s.id not in reported:
                hidden += 1
    print(f"\nQ-33: shifted Fixed starts {shifted}, hidden lateness {hidden} (20 scenarios)")
    assert shifted == 0 and hidden == 0


def test_urgent_goes_first_when_feasible():
    stops = [optimizer.Stop("a", "A", 30), optimizer.Stop("b", "B", 30, fixed_start=15 * 60), optimizer.Stop("U", "U", 30, priority="urgent")]
    dur, dist = matrix([(0, 0), (5, 5), (6, 6), (1, 1)])
    b = best_insertion(stops, dur, dist, 9 * 60, 19 * 60, "balanced")
    assert b["order"][0] == 2 and not b["late"]


def test_conflict_reported_when_unavoidable():
    # Fixed at 10:00 far away, urgent first is the only "early" option; the engine must report lateness if it can't avoid it
    stops = [optimizer.Stop("f", "Fixed", 30, fixed_start=9 * 60 + 40), optimizer.Stop("U", "U", 60, priority="urgent")]
    dur, dist = matrix([(0, 0), (8, 0), (0, 8)])
    b = best_insertion(stops, dur, dist, 9 * 60, 19 * 60, "balanced")
    assert b["order"] == [0, 1] or b["late"]


def test_q35_reason_numbers_guard():
    r = {"rank": 1, "employee": {"name": "Siddharth Joshi"}, "km": 3.3, "location_age_min": 2, "status": "Available",
         "remaining_stops": 4, "conflicts": [], "assigned_employee": True, "eta_min": None, "busy_min": 0}
    f = facts(r, "Route data unavailable")
    assert ai_plan.numbers_in("3.3 km away, 4 stops left") <= ai_plan.allowed_numbers(f)
    assert not ai_plan.numbers_in("12 min away by road") <= ai_plan.allowed_numbers(f)
    assert "road_eta_min" not in f


def login(email):
    return {"Authorization": "Bearer " + requests.post(f"{B}/auth/login", json={"email": email, "password": PW}).json()["token"]}


def test_q39_reminders_once_each():
    sid, admin = login("siddharth.joshi@acme-demo.in"), login("admin@acme-demo.in")
    cust = requests.get(f"{B}/customers?limit=5", headers=sid).json()["items"][0]
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    tag = f"TEST_rem_{uuid.uuid4().hex[:6]}"
    ids = []
    for i in range(20):
        due = dt.datetime.now(ist) + dt.timedelta(minutes=5 + i)
        r = requests.post(f"{B}/follow-ups", headers=sid, json={"customer_id": cust["id"], "date": due.strftime("%Y-%m-%d"),
                                                                "time": due.strftime("%H:%M"), "remarks": tag})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    try:
        requests.post(f"{B}/admin/test/run-reminders", headers=admin)
        requests.post(f"{B}/admin/test/run-reminders", headers=admin)
        items = requests.get(f"{B}/notifications?limit=200", headers=sid).json()["items"]
        got = [n for n in items if n["kind"] == "follow_up_due" and n["link"]["id"] in ids]
        print(f"\nQ-39: {len(got)} due reminders for 20 follow-ups after 2 runs")
        assert len(got) == 20
        assert len({n["link"]["id"] for n in got}) == 20
    finally:
        for fid in ids:
            requests.patch(f"{B}/follow-ups/{fid}", headers=sid, json={"status": "cancelled"})
