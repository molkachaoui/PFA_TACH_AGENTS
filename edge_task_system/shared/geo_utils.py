# shared/geo_utils.py
# ─────────────────────────────────────────────
# Geographic utilities used by the server's
# geo_filter step to find edges close enough
# to where the task needs to run.
# ─────────────────────────────────────────────

import math

EARTH_RADIUS_KM = 6371.0


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Returns the distance in km between two
    lat/lng coordinates using the Haversine formula.
    """
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.asin(math.sqrt(a))

    return round(EARTH_RADIUS_KM * c, 3)


def filter_by_region(edges: list, required_region: str) -> list:
    """
    Hard filter — keep only edges whose region
    matches the task's required region exactly.
    Returns list of matching edge dicts.
    """
    return [e for e in edges if e["region"] == required_region]


def filter_by_distance(edges: list, task_lat: float, task_lon: float, max_km: float) -> list:
    """
    Soft filter — keep only edges within max_km
    of the task's location.
    Adds 'distance_km' field to each returned edge.
    """
    result = []
    for edge in edges:
        dist = haversine(task_lat, task_lon, edge["latitude"], edge["longitude"])
        if dist <= max_km:
            result.append({**edge, "distance_km": dist})
    return sorted(result, key=lambda e: e["distance_km"])