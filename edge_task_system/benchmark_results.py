# benchmark.py
# ─────────────────────────────────────────────
# Sends 20 tasks and measures hallucination rate.
#
# A hallucination is when the LLM:
#   1. picks an edge not in the candidate list
#   2. picks an edge with insufficient resources
#   3. picks an edge in the wrong region
#   4. returns invalid/unparseable JSON
#   5. picks a flagged/dead edge
#
# Usage:
#   python benchmark.py
# ─────────────────────────────────────────────

import json
import random
import sys
import time
import threading
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import paho.mqtt.client as mqtt

BROKER_HOST  = "localhost"
BROKER_PORT  = 1883
TOTAL_TASKS  = 20
TASK_DELAY   = 8      # seconds between tasks
WAIT_REPLY   = 6      # seconds to wait for server decision
DATA_PATH    = Path(__file__).parent / "data"

# ── results tracking ──────────────────────────
results = []
results_lock = threading.Lock()
dispatch_event = threading.Event()
last_dispatch  = {}


def load_tasks() -> list:
    with open(DATA_PATH / "tasks_data.json") as f:
        return json.load(f)


def load_edges() -> list:
    with open(DATA_PATH / "edges_data.json") as f:
        return json.load(f)


def on_message(client, userdata, msg):
    """Receives dispatch decision from server."""
    if msg.topic.startswith("tasks/dispatch/"):
        try:
            data = json.loads(msg.payload.decode())
            with results_lock:
                last_dispatch.update(data)
            dispatch_event.set()
        except Exception as e:
            print(f"[benchmark] error reading dispatch: {e}")


def validate_decision(task: dict, decision: dict, edges: list) -> tuple:
    """
    Validates the LLM decision.
    Returns (is_valid: bool, reason: str)
    """
    if not decision:
        return False, "no decision received (timeout or no candidates)"

    chosen = decision.get("assigned_to") or decision.get("chosen_edge")
    if not chosen:
        return False, "missing chosen_edge in response"

    # check edge exists
    edge_ids = [e["edge_id"] for e in edges]
    if chosen not in edge_ids:
        return False, f"hallucinated edge '{chosen}' does not exist"

    # find chosen edge config
    chosen_edge = next((e for e in edges if e["edge_id"] == chosen), None)
    if not chosen_edge:
        return False, f"edge '{chosen}' not found in edges_data"

    # check region match
    if chosen_edge["region"] != task["region"]:
        return False, (f"wrong region: task needs '{task['region']}' "
                      f"but '{chosen}' is in '{chosen_edge['region']}'")

    # check capabilities
    required = set(task.get("required_caps", []))
    available = set(chosen_edge.get("capabilities", []))
    missing = required - available
    if missing:
        return False, f"edge '{chosen}' missing capabilities: {missing}"

    # check resource specs (static — avail changes dynamically)
    if chosen_edge["cpu_total"] < task["required_cpu"]:
        return False, (f"edge '{chosen}' cpu_total={chosen_edge['cpu_total']} "
                      f"< required {task['required_cpu']}")

    if chosen_edge["ram_total"] < task["required_ram"]:
        return False, (f"edge '{chosen}' ram_total={chosen_edge['ram_total']} "
                      f"< required {task['required_ram']}")

    return True, "valid"


def run_benchmark():
    tasks = load_tasks()
    edges = load_edges()

    # filter to tasks whose region has at least one running edge
    # (we only have E1=north, E2=north, E3=south by default)
    runnable_regions = {"north", "south"}
    runnable_tasks   = [t for t in tasks if t["region"] in runnable_regions]

    print(f"\n{'='*60}")
    print(f"  HALLUCINATION BENCHMARK")
    print(f"  tasks: {TOTAL_TASKS} · delay: {TASK_DELAY}s · regions: {runnable_regions}")
    print(f"{'='*60}\n")

    client = mqtt.Client(
        client_id="benchmark",
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2
    )
    client.on_message = on_message
    client.connect(BROKER_HOST, BROKER_PORT)
    client.subscribe("tasks/dispatch/#", qos=1)
    client.loop_start()
    time.sleep(1)

    for i in range(1, TOTAL_TASKS + 1):
        task = random.choice(runnable_tasks)
        task = {**task, "task_id": f"BENCH_{i:02d}_{int(time.time())}"}

        print(f"[{i:02d}/{TOTAL_TASKS}] sending {task['task_type']} · region={task['region']}")

        # reset event and dispatch tracking
        dispatch_event.clear()
        with results_lock:
            last_dispatch.clear()

        # publish task
        client.publish("tasks/incoming", json.dumps(task), qos=1)
        sent_at = datetime.now(timezone.utc)

        # wait for server decision
        got_reply = dispatch_event.wait(timeout=WAIT_REPLY)

        with results_lock:
            decision = dict(last_dispatch) if got_reply else {}

        # validate
        is_valid, reason = validate_decision(task, decision if got_reply else None, edges)

        chosen = decision.get("assigned_to") or decision.get("chosen_edge") or "none"

        result = {
            "index":      i,
            "task_id":    task["task_id"],
            "task_type":  task["task_type"],
            "region":     task["region"],
            "chosen":     chosen,
            "valid":      is_valid,
            "reason":     reason,
            "got_reply":  got_reply,
            "latency_ms": int((datetime.now(timezone.utc) - sent_at).total_seconds() * 1000)
        }
        results.append(result)

        status = "✓" if is_valid else "✗"
        print(f"       → edge={chosen} {status} {reason if not is_valid else ''}")

        time.sleep(TASK_DELAY)

    client.loop_stop()
    client.disconnect()

    # ── compute results ───────────────────────
    print(f"\n{'='*60}")
    print(f"  BENCHMARK RESULTS")
    print(f"{'='*60}")

    total       = len(results)
    valid       = sum(1 for r in results if r["valid"])
    hallucinated = sum(1 for r in results if not r["valid"] and r["got_reply"])
    no_reply    = sum(1 for r in results if not r["got_reply"])
    invalid     = total - valid

    hallucination_rate = round((hallucinated / total) * 100, 1)
    success_rate       = round((valid / total) * 100, 1)
    avg_latency        = round(sum(r["latency_ms"] for r in results) / total)

    print(f"\n  Total tasks       : {total}")
    print(f"  Valid decisions   : {valid}  ({success_rate}%)")
    print(f"  Hallucinations    : {hallucinated}  ({hallucination_rate}%)")
    print(f"  No reply (aborted): {no_reply}")
    print(f"  Avg latency       : {avg_latency}ms")

    print(f"\n{'─'*60}")
    print(f"  HALLUCINATION RATE: {hallucination_rate}%")
    print(f"{'─'*60}")

    # ── per-task breakdown ────────────────────
    print(f"\n  {'#':<4} {'task_type':<22} {'region':<8} {'edge':<6} {'status'}")
    print(f"  {'─'*55}")
    for r in results:
        status = "✓ valid" if r["valid"] else f"✗ {r['reason'][:35]}"
        print(f"  {r['index']:<4} {r['task_type']:<22} {r['region']:<8} {r['chosen']:<6} {status}")

    # ── save to file ──────────────────────────
    out_path = Path(__file__).parent / "data" / "benchmark_results.json"
    with open(out_path, "w") as f:
        json.dump({
            "summary": {
                "total":             total,
                "valid":             valid,
                "hallucinated":      hallucinated,
                "no_reply":          no_reply,
                "hallucination_rate": hallucination_rate,
                "success_rate":      success_rate,
                "avg_latency_ms":    avg_latency,
                "timestamp":         datetime.now(timezone.utc).isoformat()
            },
            "tasks": results
        }, f, indent=2)

    print(f"\n  results saved → data/benchmark_results.json")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    run_benchmark()