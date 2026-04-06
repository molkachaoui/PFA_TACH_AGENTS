# edge_node/agent/observer.py
# ─────────────────────────────────────────────
# Fake hardware layer for one edge.
# Updates cpu/ram/bw values every 30s.
# All other agent files read from this.
# ─────────────────────────────────────────────

import random
import threading
import time

UPDATE_INTERVAL = 30  # seconds

EDGE_PROFILES = {
    # north — high / medium / low
    "E1":  {"base_load": 0.15, "variance": 0.07, "reliability": 0.97},  # high-end, light load
    "E2":  {"base_load": 0.45, "variance": 0.12, "reliability": 0.90},  # medium, moderate load
    "E3":  {"base_load": 0.72, "variance": 0.15, "reliability": 0.80},  # low-end, heavy load
    # south — high / medium / low
    "E4":  {"base_load": 0.20, "variance": 0.08, "reliability": 0.96},  # high-end, light load
    "E5":  {"base_load": 0.50, "variance": 0.18, "reliability": 0.88},  # medium, moderate load
    "E6":  {"base_load": 0.75, "variance": 0.12, "reliability": 0.75},  # low-end, heavy load
    # east — high / medium / low
    "E7":  {"base_load": 0.25, "variance": 0.09, "reliability": 0.95},  # high-end, light load
    "E8":  {"base_load": 0.55, "variance": 0.14, "reliability": 0.86},  # medium, moderate load
    "E9":  {"base_load": 0.80, "variance": 0.10, "reliability": 0.72},  # low-end, very heavy
    # west — high / medium / low
    "E10": {"base_load": 0.18, "variance": 0.08, "reliability": 0.98},  # high-end, very light
    "E11": {"base_load": 0.40, "variance": 0.13, "reliability": 0.91},  # medium, light-moderate
    "E12": {"base_load": 0.78, "variance": 0.11, "reliability": 0.74},  # low-end, very heavy
}


class Observer:
    """
    Holds the live dynamic state of one edge.
    Background thread regenerates values every 30s.
    scorer.py and anomaly_detector.py call .read()
    to get the latest snapshot.
    """

    def __init__(self, edge: dict):
        self.edge    = edge
        self.edge_id = edge["edge_id"]

        profile = EDGE_PROFILES.get(
            self.edge_id,
            {"base_load": 0.30, "variance": 0.10, "reliability": 0.90}
        )
        self.base_load   = profile["base_load"]
        self.variance    = profile["variance"]
        self.reliability = profile["reliability"]

        self._cpu_history = []
        self._lock        = threading.Lock()
        self._state       = self._generate()

        t = threading.Thread(target=self._loop, daemon=True)
        t.start()

    def _generate(self) -> dict:
        base = self.base_load
        var  = self.variance

        cpu_load = max(0.01, min(0.99, base       + random.gauss(0, var)))
        ram_load = max(0.01, min(0.99, base * 0.8 + random.gauss(0, var * 0.6)))
        bw_load  = max(0.01, min(0.99, base * 0.5 + random.gauss(0, var * 0.4)))

        with self._lock:
            self._cpu_history.append(cpu_load)
            if len(self._cpu_history) > 10:
                self._cpu_history.pop(0)
            history = list(self._cpu_history)

        return {
            "cpu_load":     cpu_load,
            "ram_load":     ram_load,
            "bw_load":      bw_load,
            "cpu_avail":    round(self.edge["cpu_total"] * (1 - cpu_load), 2),
            "ram_avail":    round(self.edge["ram_total"] * (1 - ram_load), 2),
            "bw_avail":     round(self.edge["bw_total"]  * (1 - bw_load),  2),
            "cpu_load_pct": round(cpu_load * 100, 1),
            "ram_load_pct": round(ram_load * 100, 1),
            "bw_load_pct":  round(bw_load  * 100, 1),
            "cpu_history":  history,
            "reliability":  self.reliability,
        }

    def _loop(self):
        while True:
            time.sleep(UPDATE_INTERVAL)
            new_state = self._generate()
            with self._lock:
                self._state = new_state
            print(f"[{self.edge_id}][hardware] cpu={self._state['cpu_load_pct']}% "
                  f"ram={self._state['ram_load_pct']}%")

    def read(self) -> dict:
        with self._lock:
            return dict(self._state)