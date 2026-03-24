# edge_server/llm/hallucination_validator.py
# ─────────────────────────────────────────────
# Validates the LLM decision before dispatch.
# Checks that the chosen edge actually exists
# in the candidate list — the LLM should never
# invent an edge that wasn't presented to it.
# ─────────────────────────────────────────────


class HallucinationValidator:

    def validate(self, decision: dict, candidates: list) -> bool:
        """
        Returns True if decision is valid.
        Returns False if LLM hallucinated.

        Checks:
          1. decision has required keys
          2. chosen_edge is in the candidate list
          3. fallback_edge is in the candidate list (if provided)
          4. confidence is between 0 and 1
        """
        if not decision:
            print("[validator] decision is None")
            return False

        required_keys = ["chosen_edge", "confidence", "reason"]
        for key in required_keys:
            if key not in decision:
                print(f"[validator] missing key: {key}")
                return False

        candidate_ids = [e["edge_id"] for e in candidates]

        # chosen edge must be in candidates
        if decision["chosen_edge"] not in candidate_ids:
            print(f"[validator] hallucinated edge: {decision['chosen_edge']} "
                  f"not in {candidate_ids}")
            return False

        # fallback edge must be in candidates if provided
        fallback = decision.get("fallback_edge")
        if fallback and fallback not in candidate_ids:
            print(f"[validator] hallucinated fallback: {fallback} "
                  f"not in {candidate_ids} · clearing fallback")
            decision["fallback_edge"] = None

        # confidence must be between 0 and 1
        if not (0.0 <= float(decision["confidence"]) <= 1.0):
            print(f"[validator] invalid confidence: {decision['confidence']}")
            return False

        print(f"[validator] ✓ decision valid · "
              f"chosen={decision['chosen_edge']} "
              f"confidence={decision['confidence']}")
        return True