# edge_server/dashboard/flask_server.py
# ─────────────────────────────────────────────
# Lightweight Flask server for the dashboard.
# Three endpoints:
#
#   GET  /              → serves index.html
#   GET  /api/state     → full world model snapshot
#   GET  /api/decisions → last 50 decisions
#   POST /api/send_task → vehicle sends a task
# ─────────────────────────────────────────────

import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

from flask import Flask, jsonify, request, send_from_directory
import paho.mqtt.publish as mqtt_publish

STATIC_DIR  = Path(__file__).parent
MQTT_HOST   = "localhost"
MQTT_PORT   = 1883
TASK_TOPIC  = "tasks/incoming"

# task types per capability — vehicle picks based on zone
CAPABILITY_TASK_MAP = {
    "video_processing":    "video_processing",
    "image_classification":"image_classification",
    "ml_inference":        "ml_inference",
    "data_aggregation":    "data_aggregation",
    "compression":         "compression",
}

TASK_DESCRIPTIONS = {
    "video_processing":    "Transcode and process vehicle camera footage in real time",
    "image_classification":"Classify road signs and obstacles from vehicle sensors",
    "ml_inference":        "Run object detection model on autonomous vehicle feed",
    "data_aggregation":    "Aggregate telemetry data from vehicle sensor network",
    "compression":         "Compress vehicle sensor data before transmission",
}

TASK_RESOURCES = {
    "video_processing":    {"cpu": 18.0, "ram": 36.0, "bw": 500},
    "image_classification":{"cpu":  6.0, "ram": 12.0, "bw": 150},
    "ml_inference":        {"cpu": 24.0, "ram": 48.0, "bw": 600},
    "data_aggregation":    {"cpu":  8.0, "ram": 16.0, "bw": 250},
    "compression":         {"cpu": 16.0, "ram": 32.0, "bw": 800},
}


def create_flask_app(dashboard_state: dict, world_model) -> Flask:

    app = Flask(__name__, static_folder=str(STATIC_DIR))

    # ── serve dashboard ───────────────────────

    @app.route("/")
    def index():
        return send_from_directory(str(STATIC_DIR), "index.html")

    # ── api: full world model state ───────────

    @app.route("/api/state")
    def get_state():
        nodes     = dashboard_state.get("nodes", {})
        pro_log   = dashboard_state.get("proactive_log", [])[-20:]
        latest    = dashboard_state.get("latest_decision")
        decisions = dashboard_state.get("decisions", [])[-10:]

        # build compact node list for dashboard cards
        node_list = []
        for edge_id, node in nodes.items():
            live    = node.get("live_state", {})
            learned = node.get("learned", {})
            ident   = node.get("identity", {})
            history = node.get("history", {})

            # per-task summaries for expanded view
            task_summaries = {
                tt: data["summary"]
                for tt, data in history.items()
            }

            node_list.append({
                "edge_id":    edge_id,
                "region":     ident.get("region"),
                "zone":       ident.get("zone"),
                "latitude":   ident.get("latitude"),
                "longitude":  ident.get("longitude"),
                "capabilities": ident.get("capabilities", []),
                # live
                "is_alive":        live.get("is_alive", False),
                "cpu_load_pct":    live.get("cpu_load_pct", 0),
                "ram_load_pct":    live.get("ram_load_pct", 0),
                "bw_load_pct":     live.get("bw_load_pct", 0),
                "readiness_score": live.get("readiness_score", 0),
                "anomaly_flags":   live.get("anomaly_flags", []),
                "status":          live.get("status", "unknown"),
                "last_seen":       live.get("last_seen"),
                # learned
                "resource_stability":   learned.get("resource_stability", "unknown"),
                "drift_tendency":       learned.get("drift_tendency", "unknown"),
                "recovery_speed":       learned.get("recovery_speed", "unknown"),
                "heartbeat_regularity": learned.get("heartbeat_regularity", "unknown"),
                # history summaries
                "task_summaries": task_summaries,
            })

        pipeline_log = list(reversed(dashboard_state.get("pipeline_log", [])[-20:]))

        return jsonify({
            "nodes":           node_list,
            "proactive_log":   pro_log,
            "latest_decision": latest,
            "decisions":       decisions,
            "pipeline_log":    pipeline_log,
            "server_time":     datetime.now(timezone.utc).isoformat(),
        })

    # ── api: decision history ─────────────────

    @app.route("/api/decisions")
    def get_decisions():
        return jsonify(dashboard_state.get("decisions", []))

    # ── api: vehicle sends a task ─────────────

    @app.route("/api/send_task", methods=["POST"])
    def send_task():
        body      = request.get_json(force=True, silent=True) or {}
        task_type = body.get("task_type", "image_classification")
        region    = body.get("region", "north")
        vehicle_id = body.get("vehicle_id", "V-01")

        res  = TASK_RESOURCES.get(task_type, TASK_RESOURCES["image_classification"])
        desc = TASK_DESCRIPTIONS.get(task_type, "Generic vehicle task")

        task = {
            "task_id":            f"{vehicle_id}-{uuid.uuid4().hex[:6]}",
            "task_type":          task_type,
            "description":        desc,
            "required_cpu":       res["cpu"],
            "required_ram":       res["ram"],
            "required_bw":        res["bw"],
            "required_caps":      [task_type],
            "urgency":            body.get("urgency", "medium"),
            "region":             region,
            "estimated_duration": 10,
            "vehicle_id":         vehicle_id,
        }

        try:
            mqtt_publish.single(
                topic    = TASK_TOPIC,
                payload  = json.dumps(task),
                hostname = MQTT_HOST,
                port     = MQTT_PORT,
                qos      = 1,
            )
            # log task send to proactive log for visibility
            dashboard_state.setdefault("proactive_log", []).append({
                "ts":      datetime.now(timezone.utc).isoformat(),
                "edge_id": vehicle_id,
                "event":   "task_sent",
                "detail":  f"type={task_type} region={region}",
            })
            return jsonify({"status": "ok", "task_id": task["task_id"]})
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 500

    return app