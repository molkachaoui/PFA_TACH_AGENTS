# edge_node/executor/outcome_reporter.py
# ─────────────────────────────────────────────
# After a task finishes, publishes the
# OutcomeDelta back to the server via MQTT
# on topic edge/outcome/EN.
#
# The server stores this in the RAG vector
# store so future assignments can learn from it.
# ─────────────────────────────────────────────

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shared.models      import OutcomeDelta


class OutcomeReporter:

    def __init__(self, publisher):
        # takes the Publisher instance so it can
        # reuse the same MQTT connection
        self.publisher = publisher

    def report(self, outcome: OutcomeDelta):
        """
        Publishes the outcome delta to MQTT.
        Server picks it up and feeds it into RAG.
        """
        self.publisher.publish_outcome(outcome)