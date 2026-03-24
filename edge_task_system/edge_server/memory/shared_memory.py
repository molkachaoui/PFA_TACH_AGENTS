# edge_server/memory/shared_memory.py
# ─────────────────────────────────────────────
# Central in-memory store for the server.
# Holds the latest EdgeReport for every edge.
# Written by proactive_agent every 60s.
# Read by reactive_agent on every task arrival.
# ─────────────────────────────────────────────

import threading
from datetime import datetime, timezone


class SharedMemory:

    def __init__(self):
        self._store = {}        # { edge_id: EdgeReport dict }
        self._lock  = threading.Lock()

    # ── write ─────────────────────────────────

    def update_edge(self, edge_id: str, report: dict):
        """
        Called every time a new EdgeReport arrives
        from MQTT. Overwrites previous state.
        """
        with self._lock:
            self._store[edge_id] = {
                **report,
                "last_seen": datetime.now(timezone.utc).isoformat()
            }

    # ── read ──────────────────────────────────

    def get_edge(self, edge_id: str) -> dict | None:
        """ Returns latest report for one edge. """
        with self._lock:
            return dict(self._store.get(edge_id, {}))

    def get_all(self) -> dict:
        """ Returns latest report for all edges. """
        with self._lock:
            return {k: dict(v) for k, v in self._store.items()}

    def get_alive_edges(self, max_age_seconds: int = 120) -> list:
        """
        Returns edges that have reported recently.
        Edges silent for more than max_age_seconds
        are considered dead and excluded.
        """
        now    = datetime.now(timezone.utc)
        result = []
        with self._lock:
            for edge_id, report in self._store.items():
                try:
                    last = datetime.fromisoformat(report["last_seen"])
                    age  = (now - last).total_seconds()
                    if age <= max_age_seconds:
                        result.append(dict(report))
                except Exception:
                    pass
        return result

    def all_edge_ids(self) -> list:
        with self._lock:
            return list(self._store.keys())