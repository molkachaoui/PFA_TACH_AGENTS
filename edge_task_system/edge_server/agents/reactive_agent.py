# edge_server/agents/reactive_agent.py
# ─────────────────────────────────────────────
# Triggered every time a task arrives.
# Calls tools in sequence:
#   1. geo_filter        → region candidates
#   2. resource_filter   → qualified candidates
#   3. memory_reader     → enriched + scored
#   4. rag retriever     → similar past outcomes
#   5. llm               → final decision
#   6. dispatcher        → send to winning edge
# ─────────────────────────────────────────────

import threading
import traceback

class ReactiveAgent:

    def __init__(self, shared_memory, geo_filter, resource_filter,
                 memory_reader, retriever, prompt_builder,
                 llm_client, response_parser, validator, dispatcher,
                 indexer, affinity_table, reliability_index):

        self.memory          = shared_memory
        self.geo_filter      = geo_filter
        self.resource_filter = resource_filter
        self.memory_reader   = memory_reader
        self.retriever       = retriever
        self.prompt_builder  = prompt_builder
        self.llm             = llm_client
        self.parser          = response_parser
        self.validator       = validator
        self.dispatcher      = dispatcher
        self.indexer         = indexer
        self.affinity        = affinity_table
        self.reliability     = reliability_index

    def handle_task(self, task: dict):
        """ Called by event_router when tasks/incoming fires. """
        # run in thread so MQTT loop never blocks
        t = threading.Thread(target=self._run, args=(task,), daemon=True)
        t.start()

    def _run(self, task: dict):
     try:
        print(f"\n[reactive_agent] ── task {task['task_id']} ──────────────")

        # ── step 1: geo filter ────────────────
        all_edges = self.memory.get_alive_edges()
        if not all_edges:
            print("[reactive_agent] no alive edges · aborting")
            return

        geo_candidates = self.geo_filter.run(task, all_edges)
        if not geo_candidates:
            print("[reactive_agent] no edges in region · aborting")
            return

        # ── step 2: resource filter ───────────
        qualified = self.resource_filter.run(task, geo_candidates)
        if not qualified:
            print("[reactive_agent] no edges with enough resources · aborting")
            return

        # ── step 3: memory reader ─────────────
        enriched = self.memory_reader.enrich(qualified, task["task_type"])
        if not enriched:
            print("[reactive_agent] all candidates flagged · aborting")
            return

        # ── step 4: RAG retrieval ─────────────
        candidate_ids = [e["edge_id"] for e in enriched]
        rag_results = self.retriever.run(
            task["description"], candidate_ids, n=3
        )

        # ── step 5: LLM decision ──────────────
        prompt   = self.prompt_builder.build(task, enriched, rag_results)
        raw      = self.llm.call(prompt)
        decision = self.parser.parse(raw)

        if not self.validator.validate(decision, enriched):
            decision = {
                "chosen_edge":   enriched[0]["edge_id"],
                "confidence":    enriched[0]["combined_score"],
                "reason":        "LLM validation failed · fallback to highest score",
                "fallback_edge": enriched[1]["edge_id"] if len(enriched) > 1 else None
            }
            print(f"[reactive_agent] using fallback decision: {decision['chosen_edge']}")

        # ── step 6: dispatch ──────────────────
        self.dispatcher.dispatch(
            task          = task,
            chosen_edge   = decision["chosen_edge"],
            reason        = decision["reason"],
            fallback_edge = decision.get("fallback_edge")
        )

        print(f"[reactive_agent] ✓ task {task['task_id']} → {decision['chosen_edge']} "
              f"confidence={decision['confidence']}")
        print(f"[reactive_agent] reason: {decision['reason']}\n")

     except Exception as e:
        print(f"[reactive_agent] ERROR: {e}")
        traceback.print_exc()