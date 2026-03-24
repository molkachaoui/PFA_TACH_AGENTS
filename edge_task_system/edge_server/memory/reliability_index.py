# edge_server/memory/reliability_index.py
# ─────────────────────────────────────────────
# Tracks the rolling success rate of each edge
# across ALL task types combined.
# Updated after every OutcomeDelta.
#
# Different from affinity_table which is
# per task_type — this is the overall picture
# of how reliable an edge is in general.
# ─────────────────────────────────────────────

import threading
from collections import deque


WINDOW_SIZE = 20   # last N outcomes per edge


class ReliabilityIndex:

    def __init__(self):
        # { edge_id: deque of bool (True=success) }
        self._index = {}
        self._lock  = threading.Lock()

    # ── update ────────────────────────────────

    def update(self, edge_id: str, success: bool):
        """
        Called after every OutcomeDelta.
        Keeps a rolling window of last 20 outcomes.
        """
        with self._lock:
            if edge_id not in self._index:
                self._index[edge_id] = deque(maxlen=WINDOW_SIZE)
            self._index[edge_id].append(success)

    # ── read ──────────────────────────────────

    def get_score(self, edge_id: str) -> float:
        """
        Returns rolling success rate 0.0 → 1.0.
        Returns 0.8 (optimistic default) if no history.
        """
        with self._lock:
            outcomes = self._index.get(edge_id)
            if not outcomes or len(outcomes) == 0:
                return 0.8   # optimistic default
            return round(sum(outcomes) / len(outcomes), 3)

    def get_all(self) -> dict:
        """ Returns reliability score for all edges. """
        with self._lock:
            return {
                edge_id: round(sum(outcomes) / len(outcomes), 3)
                for edge_id, outcomes in self._index.items()
                if len(outcomes) > 0
            }