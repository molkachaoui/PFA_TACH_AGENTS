# edge_server/memory/affinity_table.py
# ─────────────────────────────────────────────
# Tracks historical performance of each edge
# per task type. Updated by proactive_agent
# after every OutcomeDelta arrives.
#
# Example entry:
#   affinity["E1"]["video_processing"] = 0.94
#   means E1 has a 94% success rate on video tasks
# ─────────────────────────────────────────────

import threading


class AffinityTable:

    def __init__(self):
        # { edge_id: { task_type: {"successes": int, "total": int} } }
        self._table = {}
        self._lock  = threading.Lock()

    # ── update after a task outcome ───────────

    def update(self, edge_id: str, task_type: str, success: bool):
        """
        Called after every OutcomeDelta arrives.
        Increments success/total counts for this
        edge + task_type pair.
        """
        with self._lock:
            if edge_id not in self._table:
                self._table[edge_id] = {}
            if task_type not in self._table[edge_id]:
                self._table[edge_id][task_type] = {"successes": 0, "total": 0}

            self._table[edge_id][task_type]["total"]    += 1
            if success:
                self._table[edge_id][task_type]["successes"] += 1

    # ── read ──────────────────────────────────

    def get_score(self, edge_id: str, task_type: str) -> float:
        """
        Returns affinity score 0.0 → 1.0.
        Returns 0.5 (neutral) if no history yet.
        """
        with self._lock:
            entry = self._table.get(edge_id, {}).get(task_type)
            if not entry or entry["total"] == 0:
                return 0.5   # neutral — no history
            return round(entry["successes"] / entry["total"], 3)

    def get_all_for_edge(self, edge_id: str) -> dict:
        """ Returns all task_type scores for one edge. """
        with self._lock:
            raw = self._table.get(edge_id, {})
            return {
                task_type: round(v["successes"] / v["total"], 3)
                for task_type, v in raw.items() if v["total"] > 0
            }

    def get_best_edge(self, task_type: str, candidate_ids: list) -> str | None:
        """
        From a list of candidate edge IDs,
        returns the one with the highest affinity
        for this task type.
        """
        best_edge  = None
        best_score = -1.0
        for edge_id in candidate_ids:
            score = self.get_score(edge_id, task_type)
            if score > best_score:
                best_score = score
                best_edge  = edge_id
        return best_edge