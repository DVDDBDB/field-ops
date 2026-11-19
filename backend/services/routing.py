"""Road data for planning: Google Routes API behind a provider interface (tests inject matrices).

Nothing here ever fabricates distances: without a successful Routes response a RouteUnavailable is raised.
Matrices are cached 5 minutes keyed on points + travel mode + 15-minute departure bucket (Q-31)."""
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Protocol

import httpx

log = logging.getLogger("routing")
NO_KEY = "Route data unavailable: Google Maps key not configured"
FAILED = "Route data unavailable — try again"
CACHE_TTL_S = 300
CALLS = {"matrix": 0, "polyline": 0}
_cache: dict = {}


class RouteUnavailable(Exception):
    def __init__(self, message: str = FAILED):
        super().__init__(message)
        self.message = message


Point = tuple[float, float]


class MatrixProvider(Protocol):
    name: str

    async def matrix(self, points: list[Point], travel_mode: str, depart_at: datetime) -> tuple[list[list[float]], list[list[float]]]:
        """Returns (durations_s, distances_m) square matrices."""

    async def polyline(self, points: list[Point], travel_mode: str, depart_at: datetime) -> list[list[float]]:
        """Road-following [[lat, lng], ...] through the points in order."""


def _mode(travel_mode: str) -> str:
    return "TWO_WHEELER" if travel_mode == "two_wheeler" else "DRIVE"


def _ll(p: Point) -> dict:
    return {"waypoint": {"location": {"latLng": {"latitude": p[0], "longitude": p[1]}}}}


def _depart(at: datetime) -> str:
    at = max(at, datetime.now(timezone.utc) + timedelta(minutes=1))  # TRAFFIC_AWARE needs a future time
    return at.isoformat().replace("+00:00", "Z")


def decode_polyline(s: str) -> list[list[float]]:
    pts, idx, lat, lng = [], 0, 0, 0
    while idx < len(s):
        for which in (0, 1):
            shift = result = 0
            while True:
                b = ord(s[idx]) - 63
                idx += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            d = ~(result >> 1) if result & 1 else result >> 1
            if which == 0:
                lat += d
            else:
                lng += d
        pts.append([lat / 1e5, lng / 1e5])
    return pts


class GoogleRoutes:
    name = "google"

    def __init__(self, key: str):
        self.key = key

    async def matrix(self, points, travel_mode, depart_at):
        n = len(points)
        body = {"origins": [_ll(p) for p in points], "destinations": [_ll(p) for p in points],
                "travelMode": _mode(travel_mode), "routingPreference": "TRAFFIC_AWARE", "departureTime": _depart(depart_at)}
        CALLS["matrix"] += 1
        log.info("Routes matrix call #%d (%d points, %s)", CALLS["matrix"], n, travel_mode)
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post("https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix", json=body, headers={
                    "X-Goog-Api-Key": self.key, "X-Goog-FieldMask": "originIndex,destinationIndex,duration,distanceMeters,condition"})
        except httpx.HTTPError:
            raise RouteUnavailable(FAILED)
        if r.status_code != 200:
            log.warning("Routes matrix failed %s: %s", r.status_code, r.text[:300])
            raise RouteUnavailable(FAILED)
        dur = [[0.0] * n for _ in range(n)]
        dist = [[0.0] * n for _ in range(n)]
        for el in r.json():
            i, j = el.get("originIndex", 0), el.get("destinationIndex", 0)
            if i == j:
                continue
            if el.get("condition") != "ROUTE_EXISTS":
                raise RouteUnavailable(FAILED)
            dur[i][j] = float(str(el.get("duration", "0s")).rstrip("s") or 0)
            dist[i][j] = float(el.get("distanceMeters", 0))
        return dur, dist

    async def polyline(self, points, travel_mode, depart_at):
        if len(points) < 2:
            return [list(p) for p in points]
        body = {"origin": _ll(points[0])["waypoint"], "destination": _ll(points[-1])["waypoint"],
                "intermediates": [_ll(p)["waypoint"] for p in points[1:-1][:25]], "travelMode": _mode(travel_mode),
                "routingPreference": "TRAFFIC_AWARE", "departureTime": _depart(depart_at)}
        CALLS["polyline"] += 1
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post("https://routes.googleapis.com/directions/v2:computeRoutes", json=body, headers={
                    "X-Goog-Api-Key": self.key, "X-Goog-FieldMask": "routes.polyline.encodedPolyline"})
        except httpx.HTTPError:
            raise RouteUnavailable(FAILED)
        if r.status_code != 200 or not r.json().get("routes"):
            raise RouteUnavailable(FAILED)
        return decode_polyline(r.json()["routes"][0]["polyline"]["encodedPolyline"])


override: Optional[MatrixProvider] = None  # tests set this to inject matrices


def provider() -> MatrixProvider:
    if override:
        return override
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        raise RouteUnavailable(NO_KEY)
    return GoogleRoutes(key)


def _key(kind: str, points: list[Point], travel_mode: str, depart_at: datetime, prov: MatrixProvider):
    return (kind, prov.name, tuple((round(a, 5), round(b, 5)) for a, b in points), travel_mode, int(depart_at.timestamp()) // 900)


async def matrix(points: list[Point], travel_mode: str, depart_at: datetime):
    prov = provider()
    k = _key("m", points, travel_mode, depart_at, prov)
    hit = _cache.get(k)
    if hit and time.time() - hit[0] < CACHE_TTL_S:
        return hit[1]
    res = await prov.matrix(points, travel_mode, depart_at)
    _cache[k] = (time.time(), res)
    return res


async def polyline(points: list[Point], travel_mode: str, depart_at: datetime):
    prov = provider()
    k = _key("p", points, travel_mode, depart_at, prov)
    hit = _cache.get(k)
    if hit and time.time() - hit[0] < CACHE_TTL_S:
        return hit[1]
    res = await prov.polyline(points, travel_mode, depart_at)
    _cache[k] = (time.time(), res)
    return res


def optimizer_label() -> str:
    return "Optimised by Google Route Optimization" if os.environ.get("GOOGLE_ROUTE_OPTIMIZATION_SA_JSON") else "Optimised by FieldPilot engine"
