"""Geocoding (Nominatim), routing (OSRM) and weather (Open-Meteo)."""
import math
import time

import requests
from django.core.cache import cache

HEADERS = {"User-Agent": "weather-truck-routing-demo/1.0"}
TRUCK_MPH = 55  # OSRM's public server times cars, so trucks are capped at this average


class ServiceError(Exception):
    pass


def get_json(url, params):
    try:
        res = requests.get(url, params=params, headers=HEADERS, timeout=30)
        res.raise_for_status()
        return res.json()
    except requests.HTTPError as exc:
        host = url.split("/")[2]
        status = exc.response.status_code if exc.response is not None else "unknown"
        if status == 429:
            raise ServiceError(
                f"{host} rate limit reached (HTTP 429). Wait a few minutes before retrying."
            ) from exc
        raise ServiceError(f"{host} is unavailable (HTTP {status}). Try again shortly.") from exc
    except (requests.RequestException, ValueError) as exc:
        raise ServiceError(f"{url.split('/')[2]} is unavailable. Try again shortly.") from exc


def geocode(place):
    key = "geo:" + "-".join(place.lower().split())
    hit = cache.get(key)
    if not hit:
        data = get_json("https://nominatim.openstreetmap.org/search",
                        {"q": place, "format": "json", "limit": 1})
        if not data:
            raise ServiceError(f"Could not find “{place}”. Add a city and state.")
        hit = (float(data[0]["lat"]), float(data[0]["lon"]))
        cache.set(key, hit, 86400)
        time.sleep(1)  # Nominatim usage policy: 1 request per second
    return hit


def osrm(points, **extra):
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    data = get_json(f"https://router.project-osrm.org/route/v1/driving/{coords}",
                    {"overview": "full", "geometries": "geojson", **extra})
    return [{"line": [(lat, lon) for lon, lat in r["geometry"]["coordinates"]],
             "miles": r["distance"] / 1609.344,
             "hours": max(r["duration"] / 3600, r["distance"] / 1609.344 / TRUCK_MPH)}
            for r in data.get("routes", [])]


def three_routes(start, end):
    routes = osrm([start, end], alternatives=3)[:3]
    if not routes:
        raise ServiceError("No drivable route was found.")
    line = routes[0]["line"]
    mid = line[len(line) // 2]
    d_lat, d_lon = end[0] - start[0], end[1] - start[1]
    # OSRM often returns fewer than 3, so detour through points beside the midpoint.
    for offset in (0.15, -0.15, 0.3, -0.3):
        if len(routes) == 3:
            break
        via = (mid[0] + d_lon * offset, mid[1] - d_lat * offset)
        try:
            extra = osrm([start, via, end], continue_straight="true")
        except ServiceError:
            continue
        if extra and all(abs(extra[0]["miles"] - r["miles"]) > 1 for r in routes):
            routes.append(extra[0])
    return routes


def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 7917.6 * math.asin(math.sqrt(h))


def sample(route, interval):
    """Points every `interval` road miles, always including both ends."""
    line = route["line"]
    steps = [haversine(a, b) for a, b in zip(line, line[1:])]
    scale = route["miles"] / (sum(steps) or 1)
    out, done, target = [(line[0], 0.0)], 0.0, interval
    for a, b, step in zip(line, line[1:], steps):
        length = step * scale
        while length and target <= done + length and target < route["miles"]:
            f = (target - done) / length
            out.append(((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f), target))
            target += interval
        done += length
    out.append((line[-1], route["miles"]))
    return out


def cell(point):
    return (round(round(point[0] * 4) / 4, 2),
            round(round(point[1] * 4) / 4, 2))


def forecasts(points, forecast_days):
    """Hourly forecasts per ~17 mile grid cell, fetched in batches and cached."""
    result, missing = {}, []
    for c in {cell(p) for p in points}:
        key = f"wx:{c[0]}:{c[1]}"
        hit = cache.get(key)
        if hit and len(hit.get("time", ())) >= forecast_days * 24:
            result[c] = hit
        else:
            missing.append(c)
    for i in range(0, len(missing), 100):
        batch = missing[i:i + 100]
        data = get_json("https://api.open-meteo.com/v1/forecast", {
            "latitude": ",".join(str(c[0]) for c in batch),
            "longitude": ",".join(str(c[1]) for c in batch),
            "hourly": "wind_speed_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph", "precipitation_unit": "inch",
            "timeformat": "unixtime", "forecast_days": forecast_days})
        for c, item in zip(batch, data if isinstance(data, list) else [data]):
            result[c] = item["hourly"]
            cache.set(f"wx:{c[0]}:{c[1]}", item["hourly"], 3600)
    return result


def weather_at(hourly, ts):
    """Wind is instantaneous; precipitation totals describe the preceding hour."""
    first = hourly["time"][0]
    near, after = round((ts - first) / 3600), math.ceil((ts - first) / 3600)
    try:
        values = (hourly["wind_speed_10m"][near],
                  hourly["rain"][after] + hourly["showers"][after],
                  hourly["snowfall"][after])
    except (IndexError, TypeError):
        values = (None,)
    if near < 0 or None in values:
        raise ServiceError("The forecast does not cover this trip. Pick an earlier departure.")
    return values
