"""Deterministic day-plan optimiser: insertion + 2-opt / or-opt local search with time windows.

Fixed stops are hard start times (waiting is allowed, lateness is heavily penalised and reported),
Urgent/High stops carry an early-placement penalty, working-day end is a soft-hard limit."""
from dataclasses import dataclass
from typing import Optional

BUFFER_MIN = 10  # arrive this early before Fixed meetings (suggested leave-by / departure)


@dataclass
class Stop:
    id: str
    name: str
    service_min: int
    fixed_start: Optional[int] = None  # minutes after local midnight
    priority: str = "medium"


PRI_W = {"urgent": 0.2, "high": 0.1}


def hhmm(m: float) -> str:
    m = int(round(m))
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def simulate(order: list[int], stops: list[Stop], dur: list[list[float]], dist: list[list[float]], start_min: float,
             day_end: Optional[float] = None) -> dict:
    """Walk an order (indices into stops; matrix index = stop index + 1, 0 = start point)."""
    rows, conflicts = [], []
    t, prev = start_min, 0
    depart = start_min
    if order:
        s0 = stops[order[0]]
        if s0.fixed_start is not None:
            depart = max(start_min, s0.fixed_start - BUFFER_MIN - dur[0][order[0] + 1] / 60)
            t = depart
    tot_km = tot_drive = tot_site = 0.0
    late_total = over = 0.0
    for i in order:
        s = stops[i]
        travel = dur[prev][i + 1] / 60
        km = dist[prev][i + 1] / 1000
        eta = t + travel
        leave_by = t
        start, late = eta, 0.0
        if s.fixed_start is not None:
            leave_by = max(t, s.fixed_start - BUFFER_MIN - travel)
            start = max(eta, s.fixed_start)
            late = max(0.0, eta - s.fixed_start)
            if late > 0.5:
                conflicts.append({"stop_id": s.id, "message": f"Can't reach {s.name} by {hhmm(s.fixed_start)} (ETA {hhmm(eta)})"})
        end = start + s.service_min
        if day_end is not None and end > day_end + 0.5:
            over += end - day_end
            conflicts.append({"stop_id": s.id, "message": f"Can't finish {s.name} within working hours (ends {hhmm(end)})"})
        rows.append({"id": s.id, "eta_min": eta, "leave_by_min": leave_by, "start_min": start, "end_min": end,
                     "travel_min": travel, "travel_km": km, "late_min": late})
        tot_km += km
        tot_drive += travel
        tot_site += s.service_min
        late_total += late
        t, prev = end, i + 1
    return {"rows": rows, "conflicts": conflicts, "depart_min": depart, "end_min": t, "km": tot_km, "drive_min": tot_drive,
            "site_min": tot_site, "late_min": late_total, "over_min": over}


def _edge_metric(mode: str, dur, dist):
    n = len(dur)
    vals_d = [dur[i][j] for i in range(n) for j in range(n) if i != j] or [1]
    vals_k = [dist[i][j] for i in range(n) for j in range(n) if i != j] or [1]
    ad, ak = (sum(vals_d) / len(vals_d)) or 1, (sum(vals_k) / len(vals_k)) or 1
    if mode == "shortest":
        return (lambda i, j: dist[i][j]), ak
    if mode == "fastest":
        return (lambda i, j: dur[i][j]), ad
    return (lambda i, j: dist[i][j] / ak + dur[i][j] / ad), 1.0


def cost(order, stops, dur, dist, start_min, day_end, mode, metric=None) -> float:
    edge, unit = metric or _edge_metric(mode, dur, dist)
    sim = simulate(order, stops, dur, dist, start_min, day_end)
    travel, prev = 0.0, 0
    for i in order:
        travel += edge(prev, i + 1)
        prev = i + 1
    pri = sum(PRI_W.get(stops[i].priority, 0) * (r["start_min"] - start_min) for i, r in zip(order, sim["rows"]))
    return travel + unit * (1000 * sim["late_min"] + 50 * sim["over_min"] + pri)


def optimise(stops: list[Stop], dur, dist, start_min: float, day_end: Optional[float], mode: str = "balanced") -> list[int]:
    n = len(stops)
    if n <= 1:
        return list(range(n))
    metric = _edge_metric(mode, dur, dist)
    f = lambda o: cost(o, stops, dur, dist, start_min, day_end, mode, metric)  # noqa: E731

    # seed 1: nearest neighbour on the mode metric
    edge = metric[0]
    left, cur, nn = set(range(n)), 0, []
    while left:
        nxt = min(sorted(left), key=lambda i: edge(cur, i + 1))
        nn.append(nxt)
        left.discard(nxt)
        cur = nxt + 1
    # seed 2: cheapest insertion, Fixed (by time) first, then Urgent, High, rest
    rank = {"urgent": 0, "high": 1}
    seq = sorted(range(n), key=lambda i: (stops[i].fixed_start is None, stops[i].fixed_start or 0, rank.get(stops[i].priority, 2), stops[i].id))
    ins: list[int] = []
    for i in seq:
        ins = min((ins[:p] + [i] + ins[p:] for p in range(len(ins) + 1)), key=f)
    # seed 3: by fixed time / priority order as given
    seeds = [nn, ins, seq]

    def improve(o: list[int]) -> tuple[float, list[int]]:
        best = f(o)
        improved = True
        while improved:
            improved = False
            for i in range(n - 1):  # 2-opt
                for j in range(i + 1, n):
                    c = o[:i] + o[i:j + 1][::-1] + o[j + 1:]
                    v = f(c)
                    if v < best - 1e-9:
                        o, best, improved = c, v, True
            for seg in (1, 2, 3):  # or-opt
                for i in range(n - seg + 1):
                    block, rest = o[i:i + seg], o[:i] + o[i + seg:]
                    for p in range(len(rest) + 1):
                        if p == i:
                            continue
                        c = rest[:p] + block + rest[p:]
                        v = f(c)
                        if v < best - 1e-9:
                            o, best, improved = c, v, True
                            break
        return best, o

    results = [improve(list(s)) for s in seeds]
    return min(results, key=lambda r: (round(r[0], 6), r[1]))[1]
