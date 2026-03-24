# edge_server/tools/memory_reader.py
# ─────────────────────────────────────────────
# Tool called by reactive_agent to enrich
# candidates with data from shared memory:
#   - readiness_score
#   - anomaly_flag
#   - reliability score
#   - affinity score for this task type
#
# This is what separates this system from a
# simple resource matcher — the agent reads
# historical intelligence before deciding.
# ─────────────────────────────────────────────


class MemoryReader:

    def __init__(self, shared_memory, affinity_table, reliability_index, anomaly_store):
        self.memory    = shared_memory
        self.affinity  = affinity_table
        self.reliability = reliability_index
        self.anomaly   = anomaly_store

    def enrich(self, candidates: list, task_type: str) -> list:
        """
        Takes qualified candidates from resource_filter.
        Adds memory-based scores to each candidate.
        Excludes edges with active anomaly flags.
        Returns enriched + filtered list.
        """
        enriched = []

        for edge in candidates:
            edge_id = edge["edge_id"]

            # exclude flagged edges
            if self.anomaly.is_flagged(edge_id):
                flag = self.anomaly.get_flag(edge_id)
                print(f"[memory_reader] {edge_id} excluded · "
                      f"anomaly={flag.get('type')} severity={flag.get('severity')}")
                continue

            # enrich with memory scores
            enriched.append({
                **edge,
                "reliability_score": self.reliability.get_score(edge_id),
                "affinity_score":    self.affinity.get_score(edge_id, task_type),
                "combined_score":    self._combined(edge, edge_id, task_type)
            })

        # sort by combined score descending
        enriched.sort(key=lambda e: e["combined_score"], reverse=True)

        print(f"[memory_reader] {len(candidates)} candidates → "
              f"{len(enriched)} after anomaly exclusion")

        return enriched

    def _combined(self, edge: dict, edge_id: str, task_type: str) -> float:
        """
        Combined score used to rank candidates
        before passing to RAG + LLM.

        Weights:
          40% readiness_score  (current resource state)
          30% reliability      (historical success rate)
          30% affinity         (success on this task type)
        """
        readiness   = edge.get("readiness_score", 0.5)
        reliability = self.reliability.get_score(edge_id)
        affinity    = self.affinity.get_score(edge_id, task_type)

        return round(
            0.4 * readiness +
            0.3 * reliability +
            0.3 * affinity,
            3
        )