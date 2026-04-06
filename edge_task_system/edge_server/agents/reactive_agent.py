# edge_server/agents/reactive_agent.py
# ─────────────────────────────────────────────
# Pure reader and decision maker.
# Triggered on every tasks/incoming message.
#
# Pipeline:
#   1. geo_filter       → region match
#   2. live_filter      → alive + resources
#   3. snapshot_builder → one clean dict per candidate
#   4. rag_retriever    → top-3 similar past episodes
#   5. llm              → final decision
#   6. validator        → hallucination guard
#   7. dispatcher       → send to winning edge
#
# Reads World Model only via:
#   world_model.get_alive_edges()
#   world_model.get_candidate_snapshot(edge_id, task_type)
# ─────────────────────────────────────────────

import threading
import traceback
from datetime import datetime, timezone


class ReactiveAgent:

    def __init__(self, world_model, geo_filter, resource_filter,
                 retriever, prompt_builder, llm_client,
                 response_parser, validator, dispatcher,
                 dashboard_state: dict):

        self.world_model    = world_model
        self.geo_filter     = geo_filter
        self.resource_filter = resource_filter
        self.retriever      = retriever
        self.prompt_builder = prompt_builder
        self.llm            = llm_client
        self.parser         = response_parser
        self.validator      = validator
        self.dispatcher     = dispatcher
        self.dashboard_state = dashboard_state

    def handle_task(self, task: dict):
        """ Called by event_router when tasks/incoming fires. """
        t = threading.Thread(target=self._run, args=(task,), daemon=True)
        t.start()

    def _run(self, task: dict):
        steps = []
        run_entry = {
            "ts":          datetime.now(timezone.utc).isoformat(),
            "task_id":     task.get("task_id"),
            "task_type":   task.get("task_type"),
            "region":      task.get("region"),
            "status":      "running",
            "steps":       steps,
            "chosen_edge": None,
            "reason":      None,
            "confidence":  None,
            "candidates":  [],
        }
        self._push_pipeline(run_entry)

        try:
            print(f"\n[reactive_agent] ── task {task['task_id']} ──────────────")

            task_type = task.get("task_type", "unknown")

            # ── step 1: geo filter ────────────
            all_alive = self.world_model.get_alive_edges()
            if not all_alive:
                steps.append({"step": "geo_filter", "label": "No alive edges in world model", "ok": False})
                run_entry["status"] = "aborted"
                self._push_pipeline(run_entry)
                print("[reactive_agent] no alive edges · aborting")
                return

            flat_alive = [self._flatten_node(n) for n in all_alive]
            geo_candidates = self.geo_filter.run(task, flat_alive)

            if not geo_candidates:
                steps.append({"step": "geo_filter", "label": f"0 / {len(flat_alive)} alive in region '{task.get('region')}'", "ok": False})
                run_entry["status"] = "aborted"
                self._push_pipeline(run_entry)
                print("[reactive_agent] no edges in region · aborting")
                return

            steps.append({"step": "geo_filter", "label": f"{len(geo_candidates)} / {len(flat_alive)} alive in region '{task.get('region')}'", "ok": True})

            # ── step 2: live filter ───────────
            qualified = self._live_filter(task, geo_candidates)

            if not qualified:
                req = f"cpu≥{task.get('required_cpu')} ram≥{task.get('required_ram')} bw≥{task.get('required_bw')}"
                steps.append({"step": "live_filter", "label": f"0 / {len(geo_candidates)} passed ({req})", "ok": False})
                run_entry["status"] = "aborted"
                self._push_pipeline(run_entry)
                print("[reactive_agent] no edges passed live filter · aborting")
                return

            req = f"cpu≥{task.get('required_cpu')} ram≥{task.get('required_ram')} bw≥{task.get('required_bw')}"
            steps.append({"step": "live_filter", "label": f"{len(qualified)} / {len(geo_candidates)} passed ({req})", "ok": True})

            # ── step 3: snapshot builder ──────
            snapshots = []
            for edge in qualified:
                snap = self.world_model.get_candidate_snapshot(
                    edge["edge_id"], task_type
                )
                if snap:
                    snapshots.append(snap)

            if not snapshots:
                steps.append({"step": "snapshot", "label": "No snapshots available", "ok": False})
                run_entry["status"] = "aborted"
                self._push_pipeline(run_entry)
                print("[reactive_agent] no snapshots available · aborting")
                return

            candidate_ids = [s["edge_id"] for s in snapshots]
            run_entry["candidates"] = candidate_ids
            steps.append({"step": "snapshot", "label": f"Built {len(snapshots)} snapshots: {candidate_ids}", "ok": True})

            # ── step 4: RAG retrieval ─────────
            rag_results = self.retriever.retrieve(
                task.get("description", task_type),
                candidate_ids,
                n=3
            )
            steps.append({"step": "rag", "label": f"{len(rag_results)} similar episodes retrieved from vector store", "ok": True})

            rag_by_edge = {}
            for r in rag_results:
                eid = r["metadata"]["edge_id"]
                rag_by_edge.setdefault(eid, []).append(r)

            enriched = []
            for snap in snapshots:
                enriched.append({
                    **snap,
                    "rag_context": rag_by_edge.get(snap["edge_id"], [])
                })

            # ── step 5: LLM decision ──────────
            steps.append({"step": "llm", "label": "Calling llama-3.3-70b-versatile via Groq...", "ok": True})
            self._push_pipeline(run_entry)

            prompt   = self.prompt_builder.build(task, enriched, rag_results)
            raw      = self.llm.call(prompt)
            decision = self.parser.parse(raw)

            steps[-1]["label"] = f"LLM responded · {len(raw)} chars · chose {decision.get('chosen_edge', '?')}"

            # ── step 6: validator ─────────────
            if not self.validator.validate(decision, enriched):
                best = max(enriched, key=lambda e: e["readiness_score"])
                decision = {
                    "chosen_edge":   best["edge_id"],
                    "confidence":    best["readiness_score"],
                    "reason":        "LLM validation failed · fallback to highest readiness",
                    "fallback_edge": enriched[1]["edge_id"] if len(enriched) > 1 else None
                }
                steps.append({"step": "validate", "label": f"Validation failed · fallback → {best['edge_id']}", "ok": False})
                print(f"[reactive_agent] fallback → {decision['chosen_edge']}")
            else:
                steps.append({"step": "validate", "label": f"Decision validated · chosen {decision['chosen_edge']} conf={round((decision.get('confidence') or 0)*100)}%", "ok": True})

            # ── step 7: dispatch ──────────────
            self.dispatcher.dispatch(
                task          = task,
                chosen_edge   = decision["chosen_edge"],
                reason        = decision["reason"],
                fallback_edge = decision.get("fallback_edge")
            )
            steps.append({"step": "dispatch", "label": f"→ {decision['chosen_edge']} via tasks/dispatch/{decision['chosen_edge']}", "ok": True})

            run_entry["chosen_edge"] = decision["chosen_edge"]
            run_entry["reason"]      = decision["reason"]
            run_entry["confidence"]  = decision.get("confidence")
            run_entry["status"]      = "completed"
            self._push_pipeline(run_entry)

            # ── log decision to dashboard ─────
            self._log_decision(task, decision, candidate_ids)

            print(f"[reactive_agent] ✓ task {task['task_id']} "
                  f"→ {decision['chosen_edge']} "
                  f"confidence={decision.get('confidence', '?')}")
            print(f"[reactive_agent] reason: {decision['reason']}\n")

        except Exception as e:
            steps.append({"step": "error", "label": str(e), "ok": False})
            run_entry["status"] = "error"
            self._push_pipeline(run_entry)
            print(f"[reactive_agent] ERROR: {e}")
            traceback.print_exc()

    def _push_pipeline(self, entry: dict):
        """ Upsert pipeline run entry in dashboard_state by task_id. """
        log = self.dashboard_state.setdefault("pipeline_log", [])
        for i, e in enumerate(log):
            if e.get("task_id") == entry.get("task_id"):
                log[i] = entry
                return
        log.append(entry)
        if len(log) > 20:
            self.dashboard_state["pipeline_log"] = log[-20:]

    # ── live filter (replaces ResourceFilter tool) ──

    def _live_filter(self, task: dict, candidates: list) -> list:
        """
        Drops edges that are:
        - not alive
        - flagged silent or overloaded
        - lacking required cpu / ram / bw
        - missing required capabilities
        """
        result = []
        req_cpu  = task.get("required_cpu", 0)
        req_ram  = task.get("required_ram", 0)
        req_bw   = task.get("required_bw", 0)
        req_caps = set(task.get("required_caps", []))

        for edge in candidates:
            if not edge.get("is_alive", False):
                continue
            flags = edge.get("anomaly_flags", [])
            if "silent" in flags or "overloaded" in flags:
                continue
            if edge.get("cpu_avail", 0) < req_cpu:
                continue
            if edge.get("ram_avail", 0) < req_ram:
                continue
            if edge.get("bw_avail", 0) < req_bw:
                continue
            caps = set(edge.get("capabilities", []))
            if req_caps and not req_caps.issubset(caps):
                continue
            result.append(edge)

        return result

    # ── helpers ───────────────────────────────

    def _flatten_node(self, node: dict) -> dict:
        """
        Merges identity + live_state into one flat dict
        so existing geo_filter and resource_filter tools
        still work without modification.
        """
        flat = {}
        flat.update(node.get("identity", {}))
        flat.update(node.get("live_state", {}))
        return flat

    def _log_decision(self, task: dict, decision: dict, candidates: list):
        entry = {
            "ts":           datetime.now(timezone.utc).isoformat(),
            "task_id":      task.get("task_id"),
            "task_type":    task.get("task_type"),
            "region":       task.get("region"),
            "candidates":   candidates,
            "chosen_edge":  decision.get("chosen_edge"),
            "confidence":   decision.get("confidence"),
            "reason":       decision.get("reason"),
            "fallback_edge": decision.get("fallback_edge"),
        }
        log = self.dashboard_state.setdefault("decisions", [])
        log.append(entry)
        # keep last 50 decisions
        if len(log) > 50:
            self.dashboard_state["decisions"] = log[-50:]
        # also store latest decision separately for quick read
        self.dashboard_state["latest_decision"] = entry