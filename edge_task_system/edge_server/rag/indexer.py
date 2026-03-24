# edge_server/rag/indexer.py
# ─────────────────────────────────────────────
# Indexes OutcomeDelta objects into the vector
# store after every task completion.
# Also bootstraps the store from history_seed.json
# on first startup.
# ─────────────────────────────────────────────

import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from shared.models import OutcomeDelta

SEED_PATH = Path(__file__).parent.parent.parent / "data" / "edges_history_seed.json"


class Indexer:

    def __init__(self, embedder, vector_store):
        self.embedder = embedder
        self.store    = vector_store

    def index_outcome(self, outcome: OutcomeDelta):
        """
        Called after every task completion.
        Embeds the text_summary and stores in ChromaDB.
        """
        doc_id    = f"{outcome.edge_id}_{outcome.task_id}_{outcome.timestamp}"
        embedding = self.embedder.encode(outcome.text_summary)
        metadata  = {
            "edge_id":            outcome.edge_id,
            "task_id":            outcome.task_id,
            "task_type":          outcome.task_type,
            "success":            str(outcome.success),
            "actual_duration":    str(outcome.actual_duration),
            "predicted_duration": str(outcome.predicted_duration),
            "cpu_used":           str(outcome.cpu_used),
            "ram_used":           str(outcome.ram_used),
        }
        self.store.add(doc_id, embedding, metadata, outcome.text_summary)
        print(f"[indexer] indexed outcome · {outcome.edge_id} "
              f"task={outcome.task_type} success={outcome.success}")

    def index_outcome_dict(self, data: dict):
        """
        Same as index_outcome but takes a raw dict
        (from MQTT message or seed file).
        """
        outcome = OutcomeDelta(
            edge_id            = data["edge_id"],
            task_id            = data.get("task_id", "seed"),
            task_type          = data["task_type"],
            task_description   = data.get("task_description", ""),
            predicted_duration = data.get("predicted_duration", 0),
            actual_duration    = data.get("actual_duration", 0),
            success            = data.get("success", True),
            cpu_used           = data.get("cpu_used", 0.0),
            ram_used           = data.get("ram_used", 0.0),
            timestamp          = data.get("timestamp", "")
        )
        self.index_outcome(outcome)

    def bootstrap_from_seed(self):
        """
        Loads history_seed.json and indexes all
        past outcomes into ChromaDB on startup.
        Skips if already indexed.
        """
        if self.store.count() > 0:
            print(f"[indexer] vector store already has {self.store.count()} docs · skipping seed")
            return

        if not SEED_PATH.exists():
            print(f"[indexer] no seed file found at {SEED_PATH}")
            return

        with open(SEED_PATH) as f:
            seeds = json.load(f)

        print(f"[indexer] bootstrapping from {len(seeds)} seed outcomes ...")
        for item in seeds:
            # use text_summary from seed if available
            if "text_summary" in item:
                doc_id    = f"{item['edge_id']}_seed_{item.get('timestamp','')}"
                embedding = self.embedder.encode(item["text_summary"])
                metadata  = {
                    "edge_id":         item["edge_id"],
                    "task_id":         "seed",
                    "task_type":       item["task_type"],
                    "success":         str(item.get("success", True)),
                    "actual_duration": str(item.get("actual_duration", 0)),
                    "predicted_duration": str(item.get("predicted_duration", 0)),
                    "cpu_used":        str(item.get("cpu_used", 0)),
                    "ram_used":        str(item.get("ram_used", 0)),
                }
                self.store.add(doc_id, embedding, metadata, item["text_summary"])
            else:
                self.index_outcome_dict(item)

        print(f"[indexer] bootstrap complete · {self.store.count()} docs in store")