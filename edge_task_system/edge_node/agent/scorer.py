# edge_node/agent/scorer.py

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shared.score_formula import compute_readiness_score


class Scorer:

    def score(self, hw: dict) -> float:
        return compute_readiness_score(
            hw["cpu_load"],
            hw["ram_load"],
            hw["bw_load"],
            hw["reliability"]
        )