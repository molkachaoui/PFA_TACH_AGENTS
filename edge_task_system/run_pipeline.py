# run_pipeline.py
# ─────────────────────────────────────────────
# Sends a random task every 40s and prints
# the full assignment pipeline in this terminal.
#
# Assumes broker + edges + server are running.
#
# Usage:
#   python run_pipeline.py          → random task loop
#   python run_pipeline.py T001     → specific task once
#   python run_pipeline.py once     → one random task
# ─────────────────────────────────────────────

import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

BROKER_HOST   = "localhost"
BROKER_PORT   = 1883
TASK_INTERVAL = 40
DATA_PATH     = Path(__file__).parent / "data"

# ── track responses from server ───────────────
# we subscribe to tasks/dispatch/# to see
# which edge the server chose
assignments = {}


def load_tasks() -> list:
    with open(DATA_PATH / "tasks_data.json") as f:
        return json.load(f)


def on_message(client, userdata, msg):
    """Called when server dispatches a task to an edge."""
    topic = msg.topic
    if topic.startswith("tasks/dispatch/"):
        edge_id = topic.split("/")[-1]
        try:
            data = json.loads(msg.payload.decode())
            task_id = data.get("task_id", "?")
            assignments[task_id] = {
                "edge_id": edge_id,
                "reason":  data.get("reason", ""),
                "time":    datetime.now(timezone.utc).isoformat()
            }
            print(f"\n{'='*50}")
            print(f"  ASSIGNMENT DECISION")
            print(f"{'='*50}")
            print(f"  task    : {task_id}")
            print(f"  → edge  : {edge_id}")
            print(f"  reason  : {data.get('reason', '')}")
            print(f"  fallback: {data.get('fallback', 'none')}")
            print(f"{'='*50}\n")
        except Exception as e:
            print(f"[pipeline] error reading dispatch: {e}")


def send_task(client: mqtt.Client, task: dict):
    """Publishes task to MQTT and prints what was sent."""
    # unique task ID per run
    task = {**task, "task_id": f"{task['task_id']}_{int(time.time())}"}

    print(f"\n{'─'*50}")
    print(f"  SENDING TASK  [{datetime.now().strftime('%H:%M:%S')}]")
    print(f"{'─'*50}")
    print(f"  id          : {task['task_id']}")
    print(f"  type        : {task['task_type']}")
    print(f"  region      : {task['region']}")
    print(f"  urgency     : {task['urgency']}")
    print(f"  cpu/ram/bw  : {task['required_cpu']}c / {task['required_ram']}GB / {task['required_bw']}Mbps")
    print(f"  capabilities: {task['required_caps']}")
    print(f"  description : {task['description']}")
    print(f"{'─'*50}")
    print(f"  waiting for server decision ...\n")

    client.publish("tasks/incoming", json.dumps(task), qos=1)


def main():
    tasks = load_tasks()
    mode  = sys.argv[1] if len(sys.argv) > 1 else "loop"

    # connect to broker
    client = mqtt.Client(client_id="pipeline_runner", callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.on_message = on_message
    client.connect(BROKER_HOST, BROKER_PORT)

    # subscribe to dispatch topic to see server decisions
    client.subscribe("tasks/dispatch/#", qos=1)
    client.loop_start()

    print(f"\n{'='*50}")
    print(f"  TASK PIPELINE RUNNER")
    print(f"  broker: {BROKER_HOST}:{BROKER_PORT}")
    print(f"  mode  : {mode}")
    print(f"{'='*50}\n")

    # give broker a moment to confirm subscription
    time.sleep(1)

    try:
        if mode == "once":
            task = random.choice(tasks)
            send_task(client, task)
            time.sleep(5)   # wait for server response

        elif mode.startswith("T"):
            matched = [t for t in tasks if t["task_id"] == mode]
            if not matched:
                print(f"task {mode} not found")
                print(f"available: {[t['task_id'] for t in tasks]}")
            else:
                send_task(client, matched[0])
                time.sleep(5)

        else:
            # loop — send one task every 40s
            print(f"  sending a task every {TASK_INTERVAL}s")
            print(f"  press Ctrl+C to stop\n")
            while True:
                task = random.choice(tasks)
                send_task(client, task)
                time.sleep(TASK_INTERVAL)

    except KeyboardInterrupt:
        print("\n[pipeline] stopped")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()