# edge_server/memory/world_model.py
# ─────────────────────────────────────────────
# The unified World Model.
# One EdgeWorldModel record per edge node.
# Replaces: SharedMemory, AffinityTable,
#           ReliabilityIndex, AnomalyStore.
#
# Structure per node:
#   IDENTITY   — static config from heartbeat
#   LIVE STATE — latest hardware snapshot
#   LEARNED    — node character from heartbeats
#   HISTORY    — per-task-type episodes + summary
# ─────────────────────────────────────────────

import threading
from collections import deque
from datetime import datetime, timezone
from typing import Optional

HISTORY_CAP      = 50    # max episodes per task type
HEARTBEAT_BUFFER = 20    # rolling window for LEARNED computation
SILENCE_THRESHOLD = 120  # seconds before node marked dead


# ── stability label thresholds ────────────────
def _stability_label(success_rate: float, total: int) -> str:
    if total < 5:
        return "insufficient_data"
    if success_rate >= 0.75:
        return "stable"
    return "unstable"


def _resource_stability_label(std_cpu: float) -> str:
    """ High stddev → unstable """
    if std_cpu < 0.08:
        return "stable"
    if std_cpu < 0.18:
        return "moderate"
    return "unstable"


def _drift_tendency_label(recent_avg: float, older_avg: float) -> str:
    if older_avg == 0:
        return "unknown"
    ratio = recent_avg / older_avg
    if ratio > 1.15:
        return "rising"
    if ratio < 0.85:
        return "falling"
    return "stable"


def _recovery_speed_label(recovery_deltas: list) -> str:
    """ How fast cpu drops after a spike """
    if not recovery_deltas:
        return "unknown"
    avg = sum(recovery_deltas) / len(recovery_deltas)
    if avg < 0.05:
        return "fast"
    if avg < 0.12:
        return "moderate"
    return "slow"


# ─────────────────────────────────────────────
# TaskTypeBucket — holds summary + episodes
# for one task type on one edge
# ─────────────────────────────────────────────

class TaskTypeBucket:

    def __init__(self, task_type: str):
        self.task_type   = task_type
        self.episodes    = deque(maxlen=HISTORY_CAP)   # capped at 50

        # summary — recomputed on every append
        self.success_rate    = 0.0
        self.avg_duration_s  = 0.0
        self.total_episodes  = 0
        self.stability       = "insufficient_data"

    def append(self, episode: dict):
        self.episodes.append(episode)
        self._recompute_summary()

    def _recompute_summary(self):
        eps = list(self.episodes)
        if not eps:
            return
        self.total_episodes = len(eps)
        self.success_rate   = round(sum(1 for e in eps if e["success"]) / len(eps), 3)
        self.avg_duration_s = round(sum(e["duration_s"] for e in eps) / len(eps), 2)
        self.stability      = _stability_label(self.success_rate, self.total_episodes)

    def to_dict(self) -> dict:
        return {
            "summary": {
                "success_rate":   self.success_rate,
                "avg_duration_s": self.avg_duration_s,
                "total_episodes": self.total_episodes,
                "stability":      self.stability,
            },
            "episodes": list(self.episodes)
        }


# ─────────────────────────────────────────────
# EdgeWorldModel — one record per edge node
# ─────────────────────────────────────────────

class EdgeWorldModel:

    def __init__(self, edge_id: str):
        self.edge_id = edge_id

        # ── IDENTITY ──────────────────────────
        self.region       = None
        self.zone         = None
        self.latitude     = None
        self.longitude    = None
        self.capabilities = []
        self.cpu_total    = None
        self.ram_total    = None
        self.bw_total     = None
        self.registered_at = datetime.now(timezone.utc).isoformat()

        # ── LIVE STATE ────────────────────────
        self.last_seen      = None
        self.is_alive       = False
        self.cpu_load_pct   = 0.0
        self.ram_load_pct   = 0.0
        self.bw_load_pct    = 0.0
        self.cpu_avail      = 0.0
        self.ram_avail      = 0.0
        self.bw_avail       = 0.0
        self.readiness_score = 0.0
        self.anomaly_flags  = []      # silent | degrading | overloaded
        self.status         = "unknown"

        # ── LEARNED ───────────────────────────
        self.resource_stability   = "unknown"
        self.drift_tendency       = "unknown"
        self.recovery_speed       = "unknown"
        self.heartbeat_regularity = "unknown"

        # internal rolling buffer — NOT exported
        self._heartbeat_buffer   = deque(maxlen=HEARTBEAT_BUFFER)
        self._last_heartbeat_ts  = None
        self._heartbeat_gaps     = deque(maxlen=HEARTBEAT_BUFFER)
        self._recovery_deltas    = deque(maxlen=10)
        self._prev_cpu           = None

        # ── HISTORY ───────────────────────────
        self._buckets: dict[str, TaskTypeBucket] = {}

    # ── IDENTITY update ───────────────────────

    def update_identity(self, report: dict):
        self.region       = report.get("region", self.region)
        self.zone         = report.get("zone", self.zone)
        self.latitude     = report.get("latitude", self.latitude)
        self.longitude    = report.get("longitude", self.longitude)
        self.capabilities = report.get("capabilities", self.capabilities)
        self.cpu_total    = report.get("cpu_total", self.cpu_total)
        self.ram_total    = report.get("ram_total", self.ram_total)
        self.bw_total     = report.get("bw_total", self.bw_total)

    # ── LIVE STATE update ─────────────────────

    def update_live_state(self, report: dict):
        self.last_seen       = datetime.now(timezone.utc).isoformat()
        self.is_alive        = True
        self.cpu_load_pct    = report.get("cpu_load_pct", 0.0)
        self.ram_load_pct    = report.get("ram_load_pct", 0.0)
        self.bw_load_pct     = report.get("bw_load_pct", 0.0)
        self.cpu_avail       = report.get("cpu_avail", 0.0)
        self.ram_avail       = report.get("ram_avail", 0.0)
        self.bw_avail        = report.get("bw_avail", 0.0)
        self.readiness_score = report.get("readiness_score", 0.0)
        self.status          = report.get("status", "active")

        # anomaly flags from self-reported anomaly_flag field
        raw_flag = report.get("anomaly_flag", "none")
        self.anomaly_flags = [raw_flag] if raw_flag not in ("none", "", None) else []

    # ── LEARNED update ────────────────────────

    def update_learned(self, report: dict):
        cpu = report.get("cpu_load_pct", 0.0)

        # feed rolling buffer
        self._heartbeat_buffer.append(cpu)

        # heartbeat gap regularity
        now = datetime.now(timezone.utc)
        if self._last_heartbeat_ts is not None:
            gap = (now - self._last_heartbeat_ts).total_seconds()
            self._heartbeat_gaps.append(gap)
        self._last_heartbeat_ts = now

        # recovery delta — how much cpu dropped from prev reading
        if self._prev_cpu is not None and self._prev_cpu > 0.80:
            delta = max(0.0, self._prev_cpu - cpu)
            self._recovery_deltas.append(delta)
        self._prev_cpu = cpu

        # recompute labels only when buffer has enough data
        buf = list(self._heartbeat_buffer)
        if len(buf) >= 4:
            mean = sum(buf) / len(buf)
            variance = sum((x - mean) ** 2 for x in buf) / len(buf)
            std  = variance ** 0.5

            self.resource_stability = _resource_stability_label(std)

            # drift: compare last half vs first half of buffer
            half = len(buf) // 2
            older_avg = sum(buf[:half]) / half
            recent_avg = sum(buf[half:]) / max(len(buf[half:]), 1)
            self.drift_tendency = _drift_tendency_label(recent_avg, older_avg)

        self.recovery_speed = _recovery_speed_label(list(self._recovery_deltas))

        # heartbeat regularity from gap stddev
        gaps = list(self._heartbeat_gaps)
        if len(gaps) >= 3:
            mean_gap = sum(gaps) / len(gaps)
            gap_var  = sum((g - mean_gap) ** 2 for g in gaps) / len(gaps)
            gap_std  = gap_var ** 0.5
            self.heartbeat_regularity = "regular" if gap_std < 10 else "irregular"

    # ── silence check (called by background loop) ──

    def check_silence(self):
        if self.last_seen is None:
            return
        now  = datetime.now(timezone.utc)
        last = datetime.fromisoformat(self.last_seen)
        age  = (now - last).total_seconds()
        if age > SILENCE_THRESHOLD:
            self.is_alive = True  # keep struct alive but flag it
            if "silent" not in self.anomaly_flags:
                self.anomaly_flags = ["silent"]
        else:
            if "silent" in self.anomaly_flags:
                self.anomaly_flags = [f for f in self.anomaly_flags if f != "silent"]

    # ── HISTORY update ────────────────────────

    def append_episode(self, task_type: str, episode: dict):
        if task_type not in self._buckets:
            self._buckets[task_type] = TaskTypeBucket(task_type)
        self._buckets[task_type].append(episode)

    def get_bucket(self, task_type: str) -> Optional[TaskTypeBucket]:
        return self._buckets.get(task_type)

    def get_all_buckets(self) -> dict:
        return {k: v.to_dict() for k, v in self._buckets.items()}

    # ── read interface ────────────────────────

    def get_candidate_snapshot(self, task_type: str) -> dict:
        """
        Returns everything the ReactiveAgent needs
        for one candidate. Read-only dict.
        """
        bucket = self._buckets.get(task_type)
        task_summary = bucket.to_dict()["summary"] if bucket else {
            "success_rate": 0.0,
            "avg_duration_s": 0.0,
            "total_episodes": 0,
            "stability": "insufficient_data"
        }
        return {
            "edge_id":      self.edge_id,
            "region":       self.region,
            "zone":         self.zone,
            "latitude":     self.latitude,
            "longitude":    self.longitude,
            "capabilities": self.capabilities,
            "cpu_total":    self.cpu_total,
            "ram_total":    self.ram_total,
            "bw_total":     self.bw_total,
            # live
            "cpu_load_pct":    self.cpu_load_pct,
            "ram_load_pct":    self.ram_load_pct,
            "bw_load_pct":     self.bw_load_pct,
            "cpu_avail":       self.cpu_avail,
            "ram_avail":       self.ram_avail,
            "bw_avail":        self.bw_avail,
            "readiness_score": self.readiness_score,
            "anomaly_flags":   list(self.anomaly_flags),
            "is_alive":        self.is_alive,
            "status":          self.status,
            # learned
            "resource_stability":   self.resource_stability,
            "drift_tendency":       self.drift_tendency,
            "recovery_speed":       self.recovery_speed,
            "heartbeat_regularity": self.heartbeat_regularity,
            # history summary for this task type
            "task_summary": task_summary,
        }

    def to_dict(self) -> dict:
        """ Full record — used by dashboard """
        return {
            "identity": {
                "edge_id":       self.edge_id,
                "region":        self.region,
                "zone":          self.zone,
                "latitude":      self.latitude,
                "longitude":     self.longitude,
                "capabilities":  self.capabilities,
                "cpu_total":     self.cpu_total,
                "ram_total":     self.ram_total,
                "bw_total":      self.bw_total,
                "registered_at": self.registered_at,
            },
            "live_state": {
                "last_seen":       self.last_seen,
                "is_alive":        self.is_alive,
                "cpu_load_pct":    self.cpu_load_pct,
                "ram_load_pct":    self.ram_load_pct,
                "bw_load_pct":     self.bw_load_pct,
                "cpu_avail":       self.cpu_avail,
                "ram_avail":       self.ram_avail,
                "bw_avail":        self.bw_avail,
                "readiness_score": self.readiness_score,
                "anomaly_flags":   list(self.anomaly_flags),
                "status":          self.status,
            },
            "learned": {
                "resource_stability":   self.resource_stability,
                "drift_tendency":       self.drift_tendency,
                "recovery_speed":       self.recovery_speed,
                "heartbeat_regularity": self.heartbeat_regularity,
            },
            "history": self.get_all_buckets()
        }


# ─────────────────────────────────────────────
# WorldModel — the registry of all edge records
# ─────────────────────────────────────────────

class WorldModel:
    """
    Owns all EdgeWorldModel records.
    ProactiveAgent is the sole writer.
    ReactiveAgent reads via get_candidate_snapshot().
    Dashboard reads via get_all_states().
    """

    def __init__(self):
        self._nodes: dict[str, EdgeWorldModel] = {}
        self._lock  = threading.Lock()

    def _get_or_create(self, edge_id: str) -> EdgeWorldModel:
        if edge_id not in self._nodes:
            self._nodes[edge_id] = EdgeWorldModel(edge_id)
        return self._nodes[edge_id]

    # ── write (ProactiveAgent only) ───────────

    def on_heartbeat(self, report: dict):
        edge_id = report.get("edge_id")
        if not edge_id:
            return
        with self._lock:
            node = self._get_or_create(edge_id)
            node.update_identity(report)
            node.update_live_state(report)
            node.update_learned(report)

    def on_outcome(self, data: dict):
        edge_id   = data.get("edge_id")
        task_type = data.get("task_type")
        if not edge_id or not task_type:
            return
        episode = {
            "task_id":     data.get("task_id", "unknown"),
            "cpu_at_time": data.get("cpu_used", 0.0),
            "ram_at_time": data.get("ram_used", 0.0),
            "duration_s":  data.get("actual_duration", 0),
            "success":     data.get("success", False),
            "timestamp":   data.get("timestamp", ""),
        }
        with self._lock:
            node = self._get_or_create(edge_id)
            node.append_episode(task_type, episode)

    def check_silence_all(self):
        """ Called by background loop every 60s """
        with self._lock:
            for node in self._nodes.values():
                node.check_silence()

    def bootstrap_history(self, seed_records: list):
        """
        Called once at startup to pre-populate
        HISTORY from edges_history_seed.json.
        """
        for item in seed_records:
            self.on_outcome(item)
        print(f"[world_model] bootstrapped history "
              f"from {len(seed_records)} seed records")

    # ── read (ReactiveAgent + Dashboard) ──────

    def get_all_node_ids(self) -> list:
        with self._lock:
            return list(self._nodes.keys())

    def get_alive_edges(self, max_age_seconds: int = SILENCE_THRESHOLD) -> list:
        """
        Returns list of full snapshot dicts
        for edges that are alive and reporting.
        """
        now    = datetime.now(timezone.utc)
        result = []
        with self._lock:
            for node in self._nodes.values():
                if not node.last_seen:
                    continue
                last = datetime.fromisoformat(node.last_seen)
                age  = (now - last).total_seconds()
                if age <= max_age_seconds:
                    result.append(node.to_dict())
        return result

    def get_candidate_snapshot(self, edge_id: str, task_type: str) -> Optional[dict]:
        with self._lock:
            node = self._nodes.get(edge_id)
            if not node:
                return None
            return node.get_candidate_snapshot(task_type)

    def get_node_dict(self, edge_id: str) -> Optional[dict]:
        with self._lock:
            node = self._nodes.get(edge_id)
            return node.to_dict() if node else None

    def get_all_states(self) -> dict:
        """ Full snapshot of all nodes — for dashboard """
        with self._lock:
            return {
                edge_id: node.to_dict()
                for edge_id, node in self._nodes.items()
            }