"""Pure risk and ranking rules (no I/O). Levels are ordered so max() picks the worst."""
LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"]
LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)


def wind_level(mph, load_lb):
    level = sum(mph >= t for t in (25, 35, 45, 55))
    if level == SEVERE and load_lb > 30_000:
        return NO_TRAVEL
    if level == HIGH and load_lb > 40_000:
        return SEVERE
    return level


def rain_level(rate):  # in/hr
    return (rate >= 0.10) + (rate >= 0.25) + (rate >= 0.50) + (rate > 1.00)


def snow_level(rate):  # in/hr
    return (rate >= 0.5) + (rate >= 1.0) + (rate >= 2.0) + (rate > 3.0)


def classify(wind, rain, snow, load_lb):
    return max(wind_level(wind, load_lb), rain_level(rain), snow_level(snow))


def summarize(checkpoints, hours):
    """Each checkpoint covers half the road to each of its neighbours."""
    miles = [0.0] * 5
    for a, b in zip(checkpoints, checkpoints[1:]):
        half = (b["mile"] - a["mile"]) / 2
        miles[a["level"]] += half
        miles[b["level"]] += half
    total = sum(miles) or 1
    return {
        "miles_by_level": [round(m, 1) for m in miles],
        "average_risk": round(sum(i * m for i, m in enumerate(miles)) / total, 2),
        "max_level": max(c["level"] for c in checkpoints),
        "hours": round(hours, 2),
    }


def rank_key(summary):
    m = summary["miles_by_level"]
    # No Travel is outside the brief's list, so it is ranked ahead of Severe.
    return (m[NO_TRAVEL], m[SEVERE], m[HIGH], summary["average_risk"], summary["hours"])
