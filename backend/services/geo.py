"""Pure geo helpers: haversine distance, jitter-filtered distance, stop detection, working hours."""
import math
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

EARTH_RADIUS_M = 6371008.8
JITTER_M = 15.0  # movement smaller than this from the last counted point is GPS jitter
STOP_RADIUS_M = 100.0
STOP_MIN_SECONDS = 300
IMPOSSIBLE_SPEED_MPS = 200 / 3.6


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def d(a: dict, b: dict) -> float:
    return haversine_m(a["lat"], a["lng"], b["lat"], b["lng"])


def accepted_points(points: list[dict], low_accuracy_m: float) -> list[dict]:
    """Points usable for distance/stops: accuracy within the low-accuracy threshold."""
    return [p for p in points if p.get("accuracy") is None or p["accuracy"] <= low_accuracy_m]


def distance_m(points: list[dict]) -> float:
    """Sum of haversine segments between successive counted points, skipping jitter (< JITTER_M)."""
    if not points:
        return 0.0
    total, anchor = 0.0, points[0]
    for p in points[1:]:
        seg = d(anchor, p)
        if seg >= JITTER_M:
            total += seg
            anchor = p
    return total


def detect_stops(points: list[dict]) -> list[dict]:
    """A stop = staying within STOP_RADIUS_M of the first point for >= STOP_MIN_SECONDS."""
    stops, i, n = [], 0, len(points)
    while i < n:
        j = i
        while j + 1 < n and d(points[i], points[j + 1]) <= STOP_RADIUS_M:
            j += 1
        dur = (points[j]["recorded_at"] - points[i]["recorded_at"]).total_seconds()
        if dur >= STOP_MIN_SECONDS:
            cluster = points[i : j + 1]
            stops.append({
                "lat": sum(p["lat"] for p in cluster) / len(cluster),
                "lng": sum(p["lng"] for p in cluster) / len(cluster),
                "arrival": points[i]["recorded_at"],
                "departure": points[j]["recorded_at"],
                "duration_min": round(dur / 60),
            })
            i = j + 1
        else:
            i += 1
    return stops


def parse_hhmm(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


def in_working_hours(settings: dict, tz: str, at: datetime) -> bool:
    local = at.astimezone(ZoneInfo(tz))
    if local.weekday() not in settings["working_days"]:
        return False
    return parse_hhmm(settings["start"]) <= local.time().replace(second=0, microsecond=0) < parse_hhmm(settings["end"])


def local_date(tz: str, at: datetime) -> str:
    return at.astimezone(ZoneInfo(tz)).date().isoformat()


def day_bounds(tz: str, date_str: str) -> tuple[datetime, datetime]:
    z = ZoneInfo(tz)
    start = datetime.fromisoformat(date_str).replace(tzinfo=z)
    return start.astimezone(timezone.utc), (start + timedelta(days=1)).astimezone(timezone.utc)


def hhmm(tz: str, at: datetime) -> str:
    return at.astimezone(ZoneInfo(tz)).strftime("%H:%M")
