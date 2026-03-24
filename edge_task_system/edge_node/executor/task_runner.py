# edge_node/executor/task_runner.py
# ─────────────────────────────────────────────
# Receives a task from the server via MQTT
# and simulates its execution.
# After finishing, hands result to
# outcome_reporter.py to publish back.
# ─────────────────────────────────────────────

import random
import time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shared.models import Task, OutcomeDelta


class TaskRunner:

    def run(self, task: Task, edge: dict, reliability: float) -> OutcomeDelta:
        """
        Simulates running a task on this edge.

        - Sleeps for a realistic duration (estimated ± variance)
        - Uses reliability to decide success/failure
        - Returns OutcomeDelta with actual vs predicted values
        """
        print(f"[{edge['edge_id']}][executor] running task {task.task_id} "
              f"type={task.task_type} estimated={task.estimated_duration}s")

        # simulate actual duration with ±20% variance
        variance       = task.estimated_duration * 0.2
        actual_duration = int(task.estimated_duration + random.gauss(0, variance))
        actual_duration = max(1, actual_duration)

        # simulate execution time (scaled down for demo — divide by 10)
        time.sleep(actual_duration / 10)

        # success based on edge reliability
        success = random.random() < reliability

        # actual resource usage ± small noise
        cpu_used = round(task.required_cpu * random.uniform(0.85, 1.1), 2)
        ram_used = round(task.required_ram * random.uniform(0.85, 1.1), 2)

        if not success:
            print(f"[{edge['edge_id']}][executor] task {task.task_id} FAILED")
        else:
            print(f"[{edge['edge_id']}][executor] task {task.task_id} done "
                  f"in {actual_duration}s")

        return OutcomeDelta(
            edge_id            = edge["edge_id"],
            task_id            = task.task_id,
            task_type          = task.task_type,
            task_description   = task.description,
            predicted_duration = task.estimated_duration,
            actual_duration    = actual_duration,
            success            = success,
            cpu_used           = cpu_used,
            ram_used           = ram_used,
        )