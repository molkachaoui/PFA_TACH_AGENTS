# edge_server/tools/dispatcher.py
# ─────────────────────────────────────────────
# Final tool called by reactive_agent.
# Publishes the task to the winning edge
# via MQTT on topic tasks/dispatch/EN.
# Also marks the edge as busy in shared memory.
# ─────────────────────────────────────────────

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shared.mqtt_topics import task_dispatch


class Dispatcher:

    def __init__(self, mqtt_client, shared_memory):
        self.mqtt   = mqtt_client
        self.memory = shared_memory

    def dispatch(self, task: dict, chosen_edge: str, reason: str, fallback_edge: str = None):
        """
        Publishes task to chosen edge via MQTT.
        Logs the assignment decision.
        """
        topic   = task_dispatch(chosen_edge)
        payload = json.dumps({
            **task,
            "assigned_to":  chosen_edge,
            "reason":       reason,
            "fallback":     fallback_edge,
            "dispatched_at": datetime.now(timezone.utc).isoformat()
        })

        self.mqtt.publish(topic, payload, qos=1)

        print(
            f"[dispatcher] task={task['task_id']} → edge={chosen_edge}\n"
            f"             reason: {reason}\n"
            f"             fallback: {fallback_edge}"
        )

        # mark edge as busy in shared memory
        edge_state = self.memory.get_edge(chosen_edge)
        if edge_state:
            edge_state["status"] = "busy"
            self.memory.update_edge(chosen_edge, edge_state)