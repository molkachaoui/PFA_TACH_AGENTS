# edge_server/llm/prompt_builder.py
# ─────────────────────────────────────────────
# Builds the prompt sent to the LLM.
# Combines:
#   - task description + requirements
#   - qualified candidates with their scores
#   - RAG top-3 similar past outcomes
#
# Output is a structured prompt that asks
# the LLM to pick the best edge and explain why.
# ─────────────────────────────────────────────


class PromptBuilder:

    def build(self, task: dict, candidates: list, rag_results: list) -> str:
        """
        Assembles the full prompt for the LLM.
        """
        prompt = []

        # ── task description ──────────────────
        prompt.append("You are an intelligent edge task scheduler.")
        prompt.append("Your job is to assign the following task to the best available edge node.\n")
        prompt.append("## Task")
        prompt.append(f"- ID          : {task['task_id']}")
        prompt.append(f"- Type        : {task['task_type']}")
        prompt.append(f"- Description : {task['description']}")
        prompt.append(f"- Region      : {task['region']}")
        prompt.append(f"- Required CPU: {task['required_cpu']} cores")
        prompt.append(f"- Required RAM: {task['required_ram']} GB")
        prompt.append(f"- Required BW : {task['required_bw']} Mbps")
        prompt.append(f"- Capabilities: {', '.join(task.get('required_caps', []))}")
        prompt.append(f"- Urgency     : {task.get('urgency', 'medium')}\n")

        # ── candidate edges ───────────────────
        prompt.append("## Candidate Edges")
        for edge in candidates:
            prompt.append(
                f"- {edge['edge_id']} | "
                f"region={edge['region']} | "
                f"cpu_avail={edge['cpu_avail']} | "
                f"ram_avail={edge['ram_avail']} | "
                f"readiness={edge.get('readiness_score', '?')} | "
                f"reliability={edge.get('reliability_score', '?')} | "
                f"affinity={edge.get('affinity_score', '?')} | "
                f"anomaly={edge.get('anomaly_flag', 'none')} | "
                f"combined_score={edge.get('combined_score', '?')}"
            )
        prompt.append("")

        # ── RAG context ───────────────────────
        if rag_results:
            prompt.append("## Similar Past Outcomes (from history)")
            for r in rag_results:
                prompt.append(f"- {r['text']}")
            prompt.append("")

        # ── instruction ───────────────────────
        prompt.append("## Instructions")
        prompt.append("Based on the task requirements, candidate scores, and past outcomes,")
        prompt.append("choose the single best edge to assign this task.")
        prompt.append("Respond ONLY with a valid JSON object in this exact format:")
        prompt.append("""{
  "chosen_edge": "E1",
  "confidence": 0.92,
  "reason": "short explanation",
  "fallback_edge": "E3"
}""")
        prompt.append("Do not include any text outside the JSON object.")

        return "\n".join(prompt)