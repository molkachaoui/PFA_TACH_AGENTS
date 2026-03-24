from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional


# ── EdgeReport ───────────────────────────────────────────
# published by simulator every 30s on topic edge/state/EN
# received and stored by server in shared_memory

@dataclass
class EdgeReport:
    edge_id:          str
    region:           str
    zone:             str
    latitude:         float
    longitude:        float
    capabilities:     List[str]

    # hardware totals (static)
    cpu_total:        float
    ram_total:        float
    bw_total:         float

    # current available (dynamic)
    cpu_avail:        float
    ram_avail:        float
    bw_avail:         float

    # load percentages (dynamic)
    cpu_load_pct:     float
    ram_load_pct:     float
    bw_load_pct:      float

    # agent self-assessment (dynamic)
    readiness_score:  float        # 0.0 → 1.0
    anomaly_flag:     str          # none · degrading · overloaded
    status:           str          # active · degraded

    timestamp:        str

    @staticmethod
    def from_dict(d: dict) -> "EdgeReport":
        return EdgeReport(**{k: v for k, v in d.items() if k in EdgeReport.__dataclass_fields__})


# ── Task ─────────────────────────────────────────────────
# arrives at server on topic tasks/incoming
# used by reactive agent to find the best edge

@dataclass
class Task:
    task_id:            str
    task_type:          str
    description:        str        # used for RAG embedding

    # resource requirements
    required_cpu:       float
    required_ram:       float
    required_bw:        float
    required_caps:      List[str]

    urgency:            str        # low · medium · high
    region:             str        # where the task must run
    estimated_duration: int        # seconds

    @staticmethod
    def from_dict(d: dict) -> "Task":
        return Task(**{k: v for k, v in d.items() if k in Task.__dataclass_fields__})


# ── OutcomeDelta ─────────────────────────────────────────
# published by edge after task completes on edge/outcome/EN
# stored in RAG vector store · used to learn edge behavior

@dataclass
class OutcomeDelta:
    edge_id:            str
    task_id:            str
    task_type:          str
    task_description:   str        # embedded into RAG

    predicted_duration: int        # what server estimated
    actual_duration:    int        # what actually happened
    success:            bool

    cpu_used:           float      # cores actually consumed
    ram_used:           float      # GB actually consumed

    timestamp:          str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # generated automatically · used as the RAG embedding text
    @property
    def text_summary(self) -> str:
        outcome = "success" if self.success else "failed"
        return (
            f"Edge {self.edge_id} {outcome} running {self.task_type} task "
            f"in region. Predicted {self.predicted_duration}s, "
            f"actual {self.actual_duration}s. "
            f"Used {self.cpu_used} CPU cores and {self.ram_used}GB RAM."
        )

    @staticmethod
    def from_dict(d: dict) -> "OutcomeDelta":
        return OutcomeDelta(**{k: v for k, v in d.items() if k in OutcomeDelta.__dataclass_fields__})