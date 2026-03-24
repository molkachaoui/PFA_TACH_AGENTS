# edge_node/agent/self_regulator.py
# ─────────────────────────────────────────────
# Autonomous self-regulation.
# If the edge detects it is overloaded it sets
# itself to capacity: reduced so the server
# knows not to assign new tasks right now.
#
# This decision is made by the edge itself —
# no server involvement needed.
# ─────────────────────────────────────────────


class SelfRegulator:

    def __init__(self):
        self.capacity = "full"      # full · reduced · unavailable
        self.cpu_threshold  = 0.85  # reduce capacity above this
        self.hard_threshold = 0.95  # unavailable above this

    def evaluate(self, hw: dict, anomaly: str) -> str:
        """
        Takes hardware snapshot + anomaly flag.
        Updates and returns current capacity state.

        full        → accept tasks normally
        reduced     → accept only low-urgency tasks
        unavailable → reject all tasks
        """
        cpu_load = hw["cpu_load"]
        ram_load = hw["ram_load"]

        if anomaly == "overloaded" or cpu_load > self.hard_threshold or ram_load > self.hard_threshold:
            self.capacity = "unavailable"

        elif cpu_load > self.cpu_threshold or anomaly == "degrading":
            self.capacity = "reduced"

        else:
            self.capacity = "full"

        return self.capacity