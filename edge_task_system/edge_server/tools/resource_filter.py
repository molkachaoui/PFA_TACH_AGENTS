# edge_server/tools/resource_filter.py
# ─────────────────────────────────────────────
# Tool called by reactive_agent at step 4.
# From the geo-filtered candidates, keeps only
# edges that have enough resources to run
# the task right now.
# ─────────────────────────────────────────────

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shared.score_formula import compute_resource_fit


class ResourceFilter:

    def run(self, task: dict, candidates: list) -> list:
        """
        Takes task requirements and candidate edges.
        Returns only edges that can handle the task,
        each enriched with a resource_fit score.
        """
        qualified = []

        for edge in candidates:
            # check capabilities first
            required_caps = set(task.get("required_caps", []))
            edge_caps     = set(edge.get("capabilities", []))
            if not required_caps.issubset(edge_caps):
                print(f"[resource_filter] {edge['edge_id']} missing caps "
                      f"{required_caps - edge_caps}")
                continue

            # check resource availability
            fit = compute_resource_fit(
                edge,
                required_cpu = task["required_cpu"],
                required_ram = task["required_ram"],
                required_bw  = task["required_bw"]
            )

            if fit == 0.0:
                print(f"[resource_filter] {edge['edge_id']} insufficient resources")
                continue

            qualified.append({**edge, "resource_fit": fit})

        # sort by resource fit descending
        qualified.sort(key=lambda e: e["resource_fit"], reverse=True)

        print(f"[resource_filter] {len(candidates)} candidates → "
              f"{len(qualified)} qualified")

        return qualified