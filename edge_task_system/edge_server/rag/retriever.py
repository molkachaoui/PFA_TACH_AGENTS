# edge_server/rag/retriever.py
# ─────────────────────────────────────────────
# Searches the vector store for the most similar
# past outcomes to the current task.
#
# Key feature: only searches within the
# candidate edge IDs from geo + resource filter.
# No point retrieving history from edges that
# can't even run the task.
# ─────────────────────────────────────────────


class Retriever:

    def __init__(self, embedder, vector_store):
        self.embedder = embedder
        self.store    = vector_store

    def retrieve(self, task_description: str, candidate_ids: list, n: int = 3) -> list:
        """
        Embeds the task description and finds the
        n most similar past outcomes, filtered to
        only the candidate edge IDs.

        Returns list of result dicts with:
          - text     : the outcome text_summary
          - metadata : edge_id, task_type, success etc.
          - distance : cosine distance (lower = more similar)
        """
        if self.store.count() == 0:
            print("[retriever] vector store is empty · no RAG context")
            return []

        embedding = self.embedder.encode(task_description)

        # filter to only candidate edges
        where = {"edge_id": {"$in": candidate_ids}} if candidate_ids else None

        results = self.store.query(
            embedding  = embedding,
            n_results  = n,
            where      = where
        )

        print(f"[retriever] found {len(results)} similar outcomes "
              f"for candidates {candidate_ids}")

        for r in results:
            print(f"  · {r['metadata']['edge_id']} "
                  f"task={r['metadata']['task_type']} "
                  f"success={r['metadata']['success']} "
                  f"dist={round(r['distance'], 3)}")

        return results