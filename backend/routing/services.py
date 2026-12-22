"""Geocoding (Photon/Nominatim), routing (OSRM) and weather (Open-Meteo)."""
import math
import os
import time

import requests
from django.core.cache import cache

HEADERS = {"User-Agent": "weather-truck-routing-demo/1.0"}
TRUCK_MPH = 55  # OSRM's public server times cars, so trucks are capped at this average


class ServiceError(Exception):
    pass


def get_json(url, params, retries=2):
    host, status = url.split("/")[2], "no response"
    for attempt in range(retries + 1):
        try:
            res = requests.get(url, params=params, headers=HEADERS, timeout=30)
            status = res.status_code
            if status in (500, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            res.raise_for_status()
            return res.json()
        except (requests.RequestException, ValueError):
            if status == 429 or attempt == retries:
                break
            time.sleep(1.5 * (attempt + 1))
    if status == 429:
        if host == "api.open-meteo.com":
            raise ServiceError(
                f"{host} rate limit reached (HTTP 429). Configure OPEN_METEO_API_KEY "
                "in Render Environment to use the customer endpoint; the free endpoint "
                "may remain unavailable until its quota resets."
            )
        if host == "customer-api.open-meteo.com":
            raise ServiceError(
                f"{host} rate limit reached (HTTP 429). Check the API key's plan and quota."
            )
        raise ServiceError(
            f"{host} rate limit reached (HTTP 429). Wait a few minutes before retrying."
        )
    raise ServiceError(f"{host} is unavailable (status: {status}). Try again shortly.")


def photon(place):
    data = get_json("https://photon.komoot.io/api/", {"q": place, "limit": 1})
    features = data.get("features", [])
    if not features:
        return None
    lon, lat = features[0]["geometry"]["coordinates"]
    return (lat, lon)


def nominatim(place):
    data = get_json("https://nominatim.openstreetmap.org/search",
                    {"q": place, "format": "json", "limit": 1})
    return (float(data[0]["lat"]), float(data[0]["lon"])) if data else None


def geocode(place):
    """Photon first (works from cloud hosts), Nominatim as a backup."""
    key = "geo:" + "-".join(place.lower().split())
    hit, failures = cache.get(key), 0
    if not hit:
        for lookup in (photon, nominatim):
            try:
                hit = lookup(place)
            except ServiceError:
                failures += 1
                continue
            if hit:
                break
        if not hit:
            if failures == 2:
                raise ServiceError("Place search is unavailable. Try again shortly.")
            raise ServiceError(f"Could not find “{place}”. Add a city and state.")
        cache.set(key, hit, 86400)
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
    """Snap to a 0.25 degree grid (about 17 miles) so nearby points share one forecast."""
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
    for i in range(0, len(missing), 50):
        batch = missing[i:i + 50]
        if i:
            time.sleep(0.5)
        params = {
            "latitude": ",".join(str(c[0]) for c in batch),
            "longitude": ",".join(str(c[1]) for c in batch),
            "hourly": "wind_speed_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph", "precipitation_unit": "inch",
            "timeformat": "unixtime", "forecast_days": forecast_days}
        api_key = os.getenv("OPEN_METEO_API_KEY", "").strip()
        endpoint = "https://api.open-meteo.com/v1/forecast"
        if api_key:
            endpoint = "https://customer-api.open-meteo.com/v1/forecast"
            params["apikey"] = api_key
        data = get_json(endpoint, params)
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
