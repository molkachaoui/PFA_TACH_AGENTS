# edge_server/agents/proactive_agent.py
# ─────────────────────────────────────────────
# Runs in background every 60s.
# Watches the edge network and keeps shared
# memory accurate — independent of tasks.
#
# Does 4 things every cycle:
#   1. detects silent edges (dead)
#   2. detects degrading edges (drift)
#   3. updates affinity + reliability from outcomes
#   4. logs network health summary
# ─────────────────────────────────────────────

import threading
import time
from datetime import datetime, timezone

CYCLE_INTERVAL = 60   # seconds
SILENCE_THRESHOLD = 120   # seconds before edge marked dead


class ProactiveAgent:

    def __init__(self, shared_memory, anomaly_store,
                 affinity_table, reliability_index, indexer):
        self.memory      = shared_memory
        self.anomaly     = anomaly_store
        self.affinity    = affinity_table
        self.reliability = reliability_index
        self.indexer     = indexer

    def start(self):
        """ Starts the background monitoring loop. """
        t = threading.Thread(target=self._loop, daemon=True)
        t.start()
        print("[proactive_agent] started · cycle every 60s")

    def _loop(self):
        while True:
            time.sleep(CYCLE_INTERVAL)
            self._run_cycle()

    def _run_cycle(self):
        print(f"\n[proactive_agent] ── cycle {datetime.now(timezone.utc).isoformat()} ──")

        alive_edges = self.memory.get_alive_edges(max_age_seconds=SILENCE_THRESHOLD)
        all_edges   = self.memory.get_all()

        # ── detect silent edges ───────────────
        for edge_id in all_edges:
            if not any(e["edge_id"] == edge_id for e in alive_edges):
                self.anomaly.set_flag(edge_id, "silent", severity="high")
                print(f"[proactive_agent] {edge_id} silent → flagged")

        # ── detect degrading / overloaded edges ─
        for edge in alive_edges:
            edge_id  = edge["edge_id"]
            anomaly  = edge.get("anomaly_flag", "none")

            if anomaly in ("degrading", "overloaded"):
                severity = "high" if anomaly == "overloaded" else "medium"
                self.anomaly.set_flag(edge_id, anomaly, severity)
                print(f"[proactive_agent] {edge_id} anomaly={anomaly} → flagged")
            else:
                # clear flag if edge recovered
                if self.anomaly.is_flagged(edge_id):
                    self.anomaly.clear_flag(edge_id)
                    print(f"[proactive_agent] {edge_id} recovered → flag cleared")

        # ── network health summary ────────────
        flagged = self.anomaly.get_all_flagged()
        print(f"[proactive_agent] alive={len(alive_edges)} "
              f"total={len(all_edges)} "
              f"flagged={len(flagged)}")

        rel = self.reliability.get_all()
        for edge_id, score in rel.items():
            print(f"  {edge_id} reliability={score}")

    def handle_outcome(self, data: dict):
        """
        Called by event_router when edge/outcome/+ fires.
        Updates affinity, reliability, and RAG store.
        """
        edge_id   = data.get("edge_id")
        task_type = data.get("task_type")
        success   = data.get("success", False)
        if isinstance(success, str):
            success = success.lower() == "true"

        # update memory
        self.affinity.update(edge_id, task_type, success)
        self.reliability.update(edge_id, success)

        # update RAG store
        self.indexer.index_outcome_dict(data)

        print(f"[proactive_agent] outcome indexed · "
              f"{edge_id} {task_type} success={success}")