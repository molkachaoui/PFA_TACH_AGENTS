# edge_node/mqtt/publisher.py
# ─────────────────────────────────────────────
# Connects to MQTT broker and publishes the
# edge report every 50s on topic edge/state/EN.
#
# Also publishes outcome deltas on
# edge/outcome/EN after a task finishes.
# ─────────────────────────────────────────────

import json
import sys
import time
import threading
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import paho.mqtt.client as mqtt

from shared.models          import EdgeReport, OutcomeDelta
from shared.mqtt_topics     import edge_state, edge_outcome
from shared.score_formula   import compute_readiness_score
from edge_node.agent.observer        import Observer
from edge_node.agent.scorer          import Scorer
from edge_node.agent.anomaly_detector import AnomalyDetector
from edge_node.agent.self_regulator  import SelfRegulator

REPORT_INTERVAL = 50   # seconds
BROKER_HOST     = "localhost"
BROKER_PORT     = 1883


class Publisher:

    def __init__(self, edge: dict):
        self.edge       = edge
        self.edge_id    = edge["edge_id"]

        # agent components
        self.observer   = Observer(edge)
        self.scorer     = Scorer()
        self.detector   = AnomalyDetector()
        self.regulator  = SelfRegulator()

        # MQTT client
        self.client = mqtt.Client(client_id=f"edge_{self.edge_id}")
        self.client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
        self.client.loop_start()

        print(f"[{self.edge_id}] connected to broker {BROKER_HOST}:{BROKER_PORT}")

    def _build_report(self) -> EdgeReport:
        """ Reads hardware + runs all agent checks → builds EdgeReport """
        hw       = self.observer.read()
        anomaly  = self.detector.detect(hw)
        capacity = self.regulator.evaluate(hw, anomaly)
        score    = self.scorer.score(hw)

        return EdgeReport(
            edge_id          = self.edge["edge_id"],
            region           = self.edge["region"],
            zone             = self.edge["zone"],
            latitude         = self.edge["latitude"],
            longitude        = self.edge["longitude"],
            capabilities     = self.edge["capabilities"],
            cpu_total        = self.edge["cpu_total"],
            ram_total        = self.edge["ram_total"],
            bw_total         = self.edge["bw_total"],
            cpu_avail        = hw["cpu_avail"],
            ram_avail        = hw["ram_avail"],
            bw_avail         = hw["bw_avail"],
            cpu_load_pct     = hw["cpu_load_pct"],
            ram_load_pct     = hw["ram_load_pct"],
            bw_load_pct      = hw["bw_load_pct"],
            readiness_score  = score,
            anomaly_flag     = anomaly,
            status           = capacity,
            timestamp        = datetime.now(timezone.utc).isoformat()
        )

    def publish_report(self):
        """ Builds and publishes one EdgeReport to MQTT. """
        report  = self._build_report()
        topic   = edge_state(self.edge_id)
        payload = json.dumps(report.__dict__)
        self.client.publish(topic, payload, qos=1)

        print(
            f"[{self.edge_id}][report] → "
            f"cpu={report.cpu_load_pct}%  "
            f"ram={report.ram_load_pct}%  "
            f"score={report.readiness_score}  "
            f"anomaly={report.anomaly_flag}  "
            f"capacity={report.status}"
        )

    def publish_outcome(self, outcome: OutcomeDelta):
        """ Publishes task outcome delta after execution. """
        topic   = edge_outcome(self.edge_id)
        payload = json.dumps(outcome.__dict__)
        self.client.publish(topic, payload, qos=1)
        print(f"[{self.edge_id}][outcome] task={outcome.task_id} "
              f"success={outcome.success} actual={outcome.actual_duration}s")

    def start(self):
      print(f"[{self.edge_id}] agent started · publishing every {REPORT_INTERVAL}s")
      while True:
        self.publish_report()
        time.sleep(REPORT_INTERVAL) # ← this line is wrongly outside the method