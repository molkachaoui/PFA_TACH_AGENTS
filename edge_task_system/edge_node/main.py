# edge_node/main.py
# ─────────────────────────────────────────────
# Entry point for one edge node.
# Pass the edge ID as argument:
#
#   python -m edge_node.main E1
#   python -m edge_node.main E2
#   python -m edge_node.main E3
#
# If no argument given, defaults to E1.
# ─────────────────────────────────────────────

import json
import sys
import threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from shared.models                       import Task
from shared.mqtt_topics                  import task_dispatch
from edge_node.mqtt.publisher            import Publisher
from edge_node.executor.task_runner      import TaskRunner
from edge_node.executor.outcome_reporter import OutcomeReporter
from edge_node.agent.observer            import EDGE_PROFILES

DATA_PATH = Path(__file__).parent.parent / "data" / "edges_data.json"


def load_edge_config(edge_id: str) -> dict:
    with open(DATA_PATH) as f:
        edges = json.load(f)
    for e in edges:
        if e["edge_id"] == edge_id:
            return e
    raise ValueError(f"Edge {edge_id} not found in edges_data.json")


def main():
    # ── read edge ID from command line ────────
    edge_id = sys.argv[1] if len(sys.argv) > 1 else "E1"

    print(f"starting edge node {edge_id} ...")
    edge    = load_edge_config(edge_id)
    profile = EDGE_PROFILES.get(edge_id, {})

    publisher = Publisher(edge)
    runner    = TaskRunner()
    reporter  = OutcomeReporter(publisher)

    # ── listen for task dispatches ────────────
    def on_message(client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode())
            task    = Task.from_dict(payload)
            print(f"[{edge_id}] received task {task.task_id}")

            def execute():
                outcome = runner.run(task, edge, profile.get("reliability", 0.90))
                reporter.report(outcome)

            threading.Thread(target=execute, daemon=True).start()

        except Exception as ex:
            print(f"[{edge_id}] error handling task: {ex}")

    dispatch_topic = task_dispatch(edge_id)
    publisher.client.subscribe(dispatch_topic, qos=1)
    publisher.client.on_message = on_message
    print(f"[{edge_id}] listening on {dispatch_topic}")

    publisher.start()


if __name__ == "__main__":
    main()