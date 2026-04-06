# edge_server/mqtt/event_router.py
# ─────────────────────────────────────────────
# Routes incoming MQTT messages to the
# correct handler.
#
# Updated to work with WorldModel instead of
# the old SharedMemory + separate memory objects.
# ─────────────────────────────────────────────

import json


class EventRouter:

    def __init__(self, world_model, reactive_agent, proactive_agent):
        self.world_model     = world_model
        self.reactive_agent  = reactive_agent
        self.proactive_agent = proactive_agent

    def route(self, topic: str, payload):
        try:
            data = json.loads(payload) if isinstance(payload, str) else json.loads(payload.decode())
        except Exception as e:
            print(f"[event_router] bad payload on {topic}: {e}")
            return

        # ── edge heartbeat ────────────────────
        if topic.startswith("edge/state/"):
            # ProactiveAgent is sole writer of World Model
            self.proactive_agent.on_heartbeat(data)

        # ── task outcome ──────────────────────
        elif topic.startswith("edge/outcome/"):
            self.proactive_agent.on_outcome(data)

        # ── incoming task ─────────────────────
        elif topic == "tasks/incoming":
            self.reactive_agent.handle_task(data)

        else:
            print(f"[event_router] unhandled topic: {topic}")