import json
import math
from datetime import datetime, timezone

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from . import risk, services


def parse(body):
    data = json.loads(body)
    depart = datetime.fromisoformat(data["departure"].replace("Z", "+00:00"))
    load, interval = float(data["load_lb"]), int(data["interval"])
    origin, dest = data["origin"].strip(), data["destination"].strip()
    ahead = (depart - datetime.now(timezone.utc)).total_seconds()
    if not (origin and dest and 0 <= load <= 200_000 and interval in (10, 25, 50)):
        raise ValueError
    if not -3600 <= ahead <= 13 * 86400:
        raise ValueError
    return origin, dest, depart.timestamp(), load, interval


def build_route(route, samples, weather, depart, load):
    checkpoints = []
    for point, mile in samples:
        eta = depart + route["hours"] * 3600 * mile / (route["miles"] or 1)
        wind, rain, snow = services.weather_at(weather[services.cell(point)], eta)
        checkpoints.append({
            "lat": point[0], "lon": point[1], "mile": round(mile, 1), "eta": eta,
            "wind": wind, "rain": round(rain, 2), "snow": round(snow, 2),
            "level": risk.classify(wind, rain, snow, load)})
    step = max(1, len(route["line"]) // 1500)
    return {"line": route["line"][::step] + [route["line"][-1]],
            "miles": round(route["miles"], 1), "checkpoints": checkpoints,
            "summary": risk.summarize(checkpoints, route["hours"])}


def forecast_days_for_trip(depart, routes, now):
    latest = max(depart + max(route["hours"], 48) * 3600 for route in routes)
    first_forecast_hour = math.floor(now / 86400) * 86400
    hours_needed = math.ceil((latest - first_forecast_hour) / 3600) + 1
    return max(1, min(16, math.ceil(hours_needed / 24)))


def heatmap(routes, depart, load, forecast_days):
    """Risk for hours 0-48 after departure on a three-lane corridor around the routes."""
    cells = {}
    for r in routes:
        for point, _ in services.sample(r, 25):
            for d in (-0.25, 0, 0.25):
                p = (point[0] + d, point[1] + d)
                cells[(round(p[0] * 4), round(p[1] * 4))] = p
    weather = services.forecasts(cells.values(), forecast_days)
    return [{"lat": p[0], "lon": p[1], "levels": [
        risk.classify(*services.weather_at(weather[services.cell(p)], depart + h * 3600), load)
        for h in range(49)]} for p in cells.values()]


@require_POST
def plan(request):
    try:
        origin, dest, depart, load, interval = parse(request.body)
    except (KeyError, ValueError, TypeError, AttributeError):
        return JsonResponse({"error": "Check all fields. Departure must be between now "
                                      "and 13 days ahead."}, status=400)
    try:
        raw = services.three_routes(services.geocode(origin), services.geocode(dest))
        samples = [services.sample(r, interval) for r in raw]
        forecast_days = forecast_days_for_trip(
            depart, raw, datetime.now(timezone.utc).timestamp())
        weather = services.forecasts(
            [p for s in samples for p, _ in s], forecast_days)
        routes = [build_route(r, s, weather, depart, load) for r, s in zip(raw, samples)]
        heat = heatmap(raw, depart, load, forecast_days)
    except services.ServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    best = min(range(len(routes)), key=lambda i: risk.rank_key(routes[i]["summary"]))
    safe = routes[best]["summary"]["max_level"] < risk.NO_TRAVEL
    return JsonResponse({"routes": routes, "heat": heat, "recommended": best if safe else None})
