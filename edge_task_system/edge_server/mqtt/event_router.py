# edge_server/mqtt/event_router.py
# ─────────────────────────────────────────────
# Receives all MQTT messages from broker_listener
# and routes them to the correct handler based
# on the topic pattern.
#
# edge/state/+    → shared_memory.update_edge
# edge/outcome/+  → proactive_agent.handle_outcome
# tasks/incoming  → reactive_agent.handle_task
# ─────────────────────────────────────────────

import json


class EventRouter:

    def __init__(self, shared_memory, reactive_agent, proactive_agent):
        self.memory    = shared_memory
        self.reactive  = reactive_agent
        self.proactive = proactive_agent

    def route(self, topic: str, payload: str):
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as e:
            print(f"[event_router] invalid JSON on {topic}: {e}")
            return

        # edge/state/E1 → update shared memory
        if topic.startswith("edge/state/"):
            edge_id = topic.split("/")[-1]
            self.memory.update_edge(edge_id, data)
            print(f"[event_router] edge state updated · {edge_id} "
                  f"score={data.get('readiness_score')} "
                  f"anomaly={data.get('anomaly_flag')}")

        # edge/outcome/E1 → proactive agent handles outcome
        elif topic.startswith("edge/outcome/"):
            edge_id = topic.split("/")[-1]
            print(f"[event_router] outcome received · {edge_id} "
                  f"task={data.get('task_id')} success={data.get('success')}")
            self.proactive.handle_outcome(data)

        # tasks/incoming → reactive agent handles task
        elif topic == "tasks/incoming":
            print(f"[event_router] task received · {data.get('task_id')} "
                  f"type={data.get('task_type')} region={data.get('region')}")
            self.reactive.handle_task(data)

        else:
            print(f"[event_router] unknown topic: {topic}")