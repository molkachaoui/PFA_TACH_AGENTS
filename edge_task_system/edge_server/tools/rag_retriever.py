# edge_server/tools/rag_retriever.py

class RAGRetriever:

    def __init__(self, retriever):
        self.retriever = retriever

    def run(self, task_description: str, candidate_ids: list, n: int = 3) -> list:
        if not candidate_ids:
            print("[rag_retriever] no candidates · skipping retrieval")
            return []

        results = self.retriever.retrieve(task_description, candidate_ids, n)
        return results