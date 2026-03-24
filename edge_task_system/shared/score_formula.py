# shared/score_formula.py
# ─────────────────────────────────────────────
# Readiness score formula used in two places:
#   1. simulator.py  — edge computes its own score
#   2. edge_server   — server verifies / re-ranks
#
# Keeping it here means both sides always use
# the exact same formula. Change it once → works
# everywhere.
# ─────────────────────────────────────────────


def compute_readiness_score(
    cpu_load: float,
    ram_load: float,
    bw_load: float,
    reliability: float
) -> float:
    """
    Returns a readiness score between 0.0 and 1.0.

    Higher score = edge is more ready to take a task.

    Weights:
      resource_score = 1 - (0.5 * cpu + 0.3 * ram + 0.2 * bw)
      final          = 0.7 * resource_score + 0.3 * reliability

    CPU has the highest weight because it is usually
    the primary bottleneck for compute tasks.
    Reliability captures historical success rate —
    an idle but unreliable edge scores lower.
    """
    resource_score = 1.0 - (0.5 * cpu_load + 0.3 * ram_load + 0.2 * bw_load)
    score = 0.7 * resource_score + 0.3 * reliability
    return round(max(0.0, min(1.0, score)), 3)


def compute_resource_fit(
    edge: dict,
    required_cpu: float,
    required_ram: float,
    required_bw: float
) -> float:
    """
    Returns how well an edge's available resources
    fit the task's requirements. 0.0 → 1.0.

    Used by the server's resource filter step to
    rank candidates after geo filtering.

    Returns 0.0 if the edge can't meet requirements at all.
    """
    cpu_ok = edge["cpu_avail"] >= required_cpu
    ram_ok = edge["ram_avail"] >= required_ram
    bw_ok  = edge["bw_avail"]  >= required_bw

    if not (cpu_ok and ram_ok and bw_ok):
        return 0.0

    # how much headroom does the edge have beyond requirements
    cpu_fit = min(edge["cpu_avail"] / required_cpu, 2.0) / 2.0
    ram_fit = min(edge["ram_avail"] / required_ram, 2.0) / 2.0
    bw_fit  = min(edge["bw_avail"]  / required_bw,  2.0) / 2.0

    return round((0.5 * cpu_fit + 0.3 * ram_fit + 0.2 * bw_fit), 3)