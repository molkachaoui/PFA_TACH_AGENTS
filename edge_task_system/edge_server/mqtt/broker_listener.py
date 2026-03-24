# edge_server/mqtt/broker_listener.py
# ─────────────────────────────────────────────
# Connects to MQTT broker and subscribes to:
#   edge/state/#     → edge reports
#   edge/outcome/#   → task outcomes
#   tasks/incoming   → new tasks to assign
#
# Routes each message to event_router.py
# which hands it to the right handler.
# ─────────────────────────────────────────────

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import paho.mqtt.client as mqtt
from shared.mqtt_topics import EDGE_STATE_ALL, EDGE_OUTCOME_ALL, TASK_INCOMING

BROKER_HOST = "localhost"
BROKER_PORT = 1883


class BrokerListener:

    def __init__(self, event_router):
        self.router = event_router
        self.client = mqtt.Client(client_id="edge_server")
        self.client.on_connect    = self._on_connect
        self.client.on_message    = self._on_message
        self.client.on_disconnect = self._on_disconnect

    def start(self):
        self.client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
        self.client.loop_start()
        print(f"[broker_listener] connected to {BROKER_HOST}:{BROKER_PORT}")

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            # subscribe to all topics
            client.subscribe(EDGE_STATE_ALL,   qos=1)
            client.subscribe(EDGE_OUTCOME_ALL, qos=1)
            client.subscribe(TASK_INCOMING,    qos=1)
            print(f"[broker_listener] subscribed to:")
            print(f"  {EDGE_STATE_ALL}")
            print(f"  {EDGE_OUTCOME_ALL}")
            print(f"  {TASK_INCOMING}")
        else:
            print(f"[broker_listener] connection failed rc={rc}")

    def _on_message(self, client, userdata, msg):
        topic   = msg.topic
        payload = msg.payload.decode()
        self.router.route(topic, payload)

    def _on_disconnect(self, client, userdata, rc):
        print(f"[broker_listener] disconnected rc={rc}")

    def get_client(self):
        """ Returns raw MQTT client for dispatcher to publish with. """
        return self.client