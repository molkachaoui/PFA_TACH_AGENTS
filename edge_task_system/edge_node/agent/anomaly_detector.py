# edge_node/agent/anomaly_detector.py
# ─────────────────────────────────────────────
# Checks the latest hardware snapshot for
# anomalies. Called by the agent before
# building the report.
#
# Three possible states:
#   none       → everything normal
#   degrading  → cpu rising fast vs recent avg
#   overloaded → cpu or ram above 90%
# ─────────────────────────────────────────────


class AnomalyDetector:

    def detect(self, hw: dict) -> str:
        """
        Takes a hardware snapshot from Observer.read()
        Returns anomaly string: none · degrading · overloaded
        """
        cpu_load    = hw["cpu_load"]
        ram_load    = hw["ram_load"]
        cpu_history = hw["cpu_history"]

        # check overload first — most critical
        if cpu_load > 0.90 or ram_load > 0.90:
            return "overloaded"

        # check drift — cpu is 1.8x higher than recent average
        if len(cpu_history) >= 3:
            avg = sum(cpu_history[-3:]) / 3
            if avg > 0 and cpu_load > avg * 1.8:
                return "degrading"

        return "none"