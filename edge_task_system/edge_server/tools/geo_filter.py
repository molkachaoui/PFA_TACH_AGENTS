# edge_server/tools/geo_filter.py
# ─────────────────────────────────────────────
# Tool called by reactive_agent at step 3.
# Filters all known edges down to only those
# geographically relevant to the task.
#
# Two-stage filter:
#   1. hard filter by region name (exact match)
#   2. soft filter by distance (Haversine)
# ─────────────────────────────────────────────

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shared.geo_utils import filter_by_region, filter_by_distance


class GeoFilter:

    def run(self, task: dict, all_edges: list, max_km: float = 300.0) -> list:
        """
        Takes a task dict and list of all edge state dicts.
        Returns filtered list of candidate edges.

        Steps:
          1. filter by task required_region (exact match)
          2. filter by Haversine distance <= max_km
          3. return sorted by distance (closest first)
        """
        # step 1 — region hard filter
        regional = filter_by_region(all_edges, task["region"])

        if not regional:
            print(f"[geo_filter] no edges found in region '{task['region']}'")
            return []

        # step 2 — distance soft filter
        # tasks don't always have lat/lng so we use region center if missing
        task_lat = task.get("latitude",  self._region_center(task["region"])[0])
        task_lon = task.get("longitude", self._region_center(task["region"])[1])

        nearby = filter_by_distance(regional, task_lat, task_lon, max_km)

        print(f"[geo_filter] region='{task['region']}' → "
              f"{len(regional)} regional · {len(nearby)} within {max_km}km")

        return nearby

    def _region_center(self, region: str) -> tuple:
        """
        Approximate center coordinates per region.
        Used when task has no explicit lat/lng.
        """
        centers = {
            "north": (36.806, 10.181),
            "south": (33.881,  9.537),
            "east":  (33.878, 10.097),
            "west":  (36.452,  8.782),
        }
        return centers.get(region, (36.806, 10.181))