# edge_server/agents/proactive_agent.py
# ─────────────────────────────────────────────
# Sole writer of the World Model.
# Two triggers + one background loop:
#
#   on_heartbeat()  → called by event_router
#                     on every edge/state/EN
#
#   on_outcome()    → called by event_router
#                     on every edge/outcome/EN
#
#   _loop()         → background thread every 60s
#                     silence detection only
# ─────────────────────────────────────────────

import threading
import time
from datetime import datetime, timezone

CYCLE_INTERVAL = 60   # seconds


class ProactiveAgent:

    def __init__(self, world_model, indexer, dashboard_state: dict):
        self.world_model     = world_model
        self.indexer         = indexer
        self.dashboard_state = dashboard_state   # shared dict → Flask reads this

    def start(self):
        t = threading.Thread(target=self._loop, daemon=True)
        t.start()
        print("[proactive_agent] started · cycle every 60s")

    # ── Trigger 1: heartbeat ──────────────────

    def on_heartbeat(self, report: dict):
        """
        Called by event_router on every edge/state/EN.
        Updates IDENTITY + LIVE STATE + LEARNED.
        """
        edge_id = report.get("edge_id", "?")

        # 1. write to World Model
        self.world_model.on_heartbeat(report)

        # 2. push update to dashboard state
        self._push_node_to_dashboard(edge_id)

        # 3. log activity
        flags = report.get("anomaly_flag", "none")
        score = report.get("readiness_score", 0.0)
        self._log_activity(
            edge_id = edge_id,
            event   = "heartbeat",
            detail  = f"score={score:.2f} flags={flags}"
        )

        print(f"[proactive_agent] heartbeat · {edge_id} "
              f"score={score:.2f} flags={flags}")

    # ── Trigger 2: outcome ────────────────────

    def on_outcome(self, data: dict):
        """
        Called by event_router on every edge/outcome/EN.
        Updates HISTORY + syncs ChromaDB async.
        """
        edge_id   = data.get("edge_id", "?")
        task_type = data.get("task_type", "?")
        success   = data.get("success", False)
        if isinstance(success, str):
            success = success.lower() == "true"
            data["success"] = success

        # 1. write episode to World Model
        self.world_model.on_outcome(data)

        # 2. push updated node to dashboard
        self._push_node_to_dashboard(edge_id)

        # 3. sync ChromaDB asynchronously — never block World Model
        t = threading.Thread(
            target=self._sync_chromadb,
            args=(data,),
            daemon=True
        )
        t.start()

        # 4. log activity
        self._log_activity(
            edge_id = edge_id,
            event   = "outcome",
            detail  = f"task={task_type} success={success}"
        )

        print(f"[proactive_agent] outcome · {edge_id} "
              f"task={task_type} success={success}")

    # ── background loop ───────────────────────

    def _loop(self):
        while True:
            time.sleep(CYCLE_INTERVAL)
            self._run_cycle()

    def _run_cycle(self):
        print(f"\n[proactive_agent] ── cycle "
              f"{datetime.now(timezone.utc).isoformat()} ──")

        # silence detection — only job of the loop
        self.world_model.check_silence_all()

        # push all nodes to dashboard after silence check
        all_states = self.world_model.get_all_states()
        for edge_id in all_states:
            self._push_node_to_dashboard(edge_id)

        alive = [
            e for e in all_states.values()
            if e["live_state"]["is_alive"]
               and "silent" not in e["live_state"]["anomaly_flags"]
        ]
        flagged = [
            e for e in all_states.values()
            if e["live_state"]["anomaly_flags"]
        ]
        print(f"[proactive_agent] alive={len(alive)} "
              f"total={len(all_states)} "
              f"flagged={len(flagged)}")

    # ── internal helpers ──────────────────────

    def _sync_chromadb(self, data: dict):
        """ Async ChromaDB sync — fire and forget """
        try:
            self.indexer.index_outcome_dict(data)
        except Exception as e:
            print(f"[proactive_agent] chromadb sync error: {e}")

    def _push_node_to_dashboard(self, edge_id: str):
        """ Writes latest node state into shared dashboard dict """
        node = self.world_model.get_node_dict(edge_id)
        if node:
            self.dashboard_state["nodes"][edge_id] = node

    def _log_activity(self, edge_id: str, event: str, detail: str):
        """ Appends one entry to proactive activity log """
        entry = {
            "ts":      datetime.now(timezone.utc).isoformat(),
            "edge_id": edge_id,
            "event":   event,
            "detail":  detail,
        }
        log = self.dashboard_state.setdefault("proactive_log", [])
        log.append(entry)
        # keep last 100 entries only
        if len(log) > 100:
            self.dashboard_state["proactive_log"] = log[-100:]