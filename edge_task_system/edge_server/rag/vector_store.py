# edge_server/rag/vector_store.py
# ─────────────────────────────────────────────
# Persistent vector store using ChromaDB.
# Stores outcome embeddings so the server can
# find similar past tasks during assignment.
#
# Each document stored is one OutcomeDelta
# with its text_summary as the embedding text.
# ─────────────────────────────────────────────

import chromadb
from pathlib import Path

DB_PATH         = str(Path(__file__).parent.parent.parent / "data" / "chroma_db")
COLLECTION_NAME = "outcome_history"


class VectorStore:

    def __init__(self):
        self.client     = chromadb.PersistentClient(path=DB_PATH)
        self.collection = self.client.get_or_create_collection(
            name     = COLLECTION_NAME,
            metadata = {"hnsw:space": "cosine"}
        )
        print(f"[vector_store] collection '{COLLECTION_NAME}' "
              f"· {self.collection.count()} docs")

    def add(self, doc_id: str, embedding: list, metadata: dict, text: str):
        """
        Adds one outcome to the vector store.
        doc_id   : unique ID (e.g. edge_id + task_id + timestamp)
        embedding: vector from Embedder.encode()
        metadata : dict with edge_id, task_type, success etc.
        text     : original text_summary (stored for reference)
        """
        self.collection.upsert(
            ids        = [doc_id],
            embeddings = [embedding],
            metadatas  = [metadata],
            documents  = [text]
        )

    def query(self, embedding: list, n_results: int = 3, where: dict = None) -> list:
        """
        Finds the n most similar past outcomes.
        where: optional filter e.g. {"edge_id": {"$in": ["E1","E3"]}}
        Returns list of result dicts.
        """
        kwargs = {
            "query_embeddings": [embedding],
            "n_results":        min(n_results, self.collection.count()),
            "include":          ["documents", "metadatas", "distances"]
        }
        if where:
            kwargs["where"] = where

        results = self.collection.query(**kwargs)

        # flatten into a clean list
        output = []
        for i in range(len(results["ids"][0])):
            output.append({
                "id":       results["ids"][0][i],
                "text":     results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i]
            })
        return output

    def count(self) -> int:
        return self.collection.count()