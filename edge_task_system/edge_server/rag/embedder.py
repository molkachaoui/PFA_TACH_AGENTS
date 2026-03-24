# edge_server/rag/embedder.py
# ─────────────────────────────────────────────
# Converts text into vector embeddings.
# Used by indexer (store outcomes) and
# retriever (search for similar outcomes).
#
# Uses sentence-transformers locally —
# no API key needed, runs offline.
# ─────────────────────────────────────────────

from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"   # small · fast · good quality


class Embedder:

    def __init__(self):
        print(f"[embedder] loading model {MODEL_NAME} ...")
        self.model = SentenceTransformer(MODEL_NAME)
        print(f"[embedder] model ready")

    def encode(self, text: str) -> list:
        """
        Converts a text string into a vector.
        Returns a list of floats.
        """
        return self.model.encode(text).tolist()

    def encode_batch(self, texts: list) -> list:
        """
        Encodes multiple texts at once — faster
        than calling encode() in a loop.
        """
        return self.model.encode(texts).tolist()