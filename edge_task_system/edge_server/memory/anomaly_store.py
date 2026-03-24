# edge_server/memory/anomaly_store.py
# ─────────────────────────────────────────────
# Stores active anomaly flags for each edge.
# Updated by proactive_agent when it detects
# silence, drift, or overload.
# Read by reactive_agent to exclude bad edges.
# ─────────────────────────────────────────────

import threading
from datetime import datetime, timezone


class AnomalyStore:

    def __init__(self):
        # { edge_id: { "type": str, "since": str, "severity": str } }
        self._flags = {}
        self._lock  = threading.Lock()

    # ── write ─────────────────────────────────

    def set_flag(self, edge_id: str, anomaly_type: str, severity: str = "medium"):
        """
        Sets an anomaly flag for an edge.
        anomaly_type : none · degrading · overloaded · silent
        severity     : low · medium · high
        """
        if anomaly_type == "none":
            self.clear_flag(edge_id)
            return
        with self._lock:
            self._flags[edge_id] = {
                "type":     anomaly_type,
                "severity": severity,
                "since":    datetime.now(timezone.utc).isoformat()
            }

    def clear_flag(self, edge_id: str):
        """ Clears anomaly flag when edge recovers. """
        with self._lock:
            self._flags.pop(edge_id, None)

    # ── read ──────────────────────────────────

    def get_flag(self, edge_id: str) -> dict | None:
        with self._lock:
            return dict(self._flags.get(edge_id, {}))

    def is_flagged(self, edge_id: str) -> bool:
        with self._lock:
            return edge_id in self._flags

    def get_all_flagged(self) -> dict:
        with self._lock:
            return {k: dict(v) for k, v in self._flags.items()}

    def get_healthy_edges(self, candidate_ids: list) -> list:
        """
        From a list of candidates, returns only
        those with no active anomaly flag.
        """
        with self._lock:
            return [e for e in candidate_ids if e not in self._flags]