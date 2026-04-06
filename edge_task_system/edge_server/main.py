# edge_server/main.py
# ─────────────────────────────────────────────
# Entry point for the edge server.
# Startup order:
#   1. dashboard state (shared dict)
#   2. world model
#   3. RAG pipeline
#   4. LLM layer
#   5. tools
#   6. agents
#   7. MQTT listener
#   8. Flask dashboard (background thread)
# ─────────────────────────────────────────────

import sys
import time
import json
import threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

# ── world model ───────────────────────────────
from edge_server.memory.world_model import WorldModel

# ── rag ───────────────────────────────────────
from edge_server.rag.embedder     import Embedder
from edge_server.rag.vector_store import VectorStore
from edge_server.rag.indexer      import Indexer
from edge_server.rag.retriever    import Retriever

# ── llm ───────────────────────────────────────
from edge_server.llm.llm_client              import LLMClient
from edge_server.llm.prompt_builder          import PromptBuilder
from edge_server.llm.response_parser         import ResponseParser
from edge_server.llm.hallucination_validator import HallucinationValidator

# ── tools (geo_filter still used by reactive agent) ──
from edge_server.tools.geo_filter  import GeoFilter
from edge_server.tools.dispatcher  import Dispatcher

# ── agents ────────────────────────────────────
from edge_server.agents.reactive_agent  import ReactiveAgent
from edge_server.agents.proactive_agent import ProactiveAgent

# ── mqtt ──────────────────────────────────────
from edge_server.mqtt.event_router    import EventRouter
from edge_server.mqtt.broker_listener import BrokerListener

# ── dashboard ─────────────────────────────────
from edge_server.dashboard.flask_server import create_flask_app

SEED_PATH = Path(__file__).parent.parent / "data" / "edges_history_seed.json"


def main():
    print("=" * 50)
    print("  edge server starting")
    print("=" * 50)

    # ── 1. shared dashboard state ─────────────
    # Simple dict shared between agents and Flask.
    # Agents write → Flask reads on every GET.
    dashboard_state = {
        "nodes":           {},
        "decisions":       [],
        "latest_decision": None,
        "proactive_log":   [],
    }

    # ── 2. world model ────────────────────────
    print("\n[main] initialising world model ...")
    world_model = WorldModel()

    # bootstrap history from seed file
    if SEED_PATH.exists():
        with open(SEED_PATH) as f:
            seeds = json.load(f)
        world_model.bootstrap_history(seeds)
        # also populate dashboard nodes dict from seed
        for edge_id in world_model.get_all_node_ids():
            node = world_model.get_node_dict(edge_id)
            if node:
                dashboard_state["nodes"][edge_id] = node
    else:
        print(f"[main] no seed file at {SEED_PATH}")

    # ── 3. RAG pipeline ───────────────────────
    print("\n[main] initialising RAG pipeline ...")
    embedder     = Embedder()
    vector_store = VectorStore()
    indexer      = Indexer(embedder, vector_store)
    retriever    = Retriever(embedder, vector_store)

    # bootstrap ChromaDB from seed (existing logic unchanged)
    indexer.bootstrap_from_seed()

    # ── 4. LLM layer ──────────────────────────
    print("\n[main] initialising LLM layer ...")
    llm_client     = LLMClient()
    prompt_builder = PromptBuilder()
    parser         = ResponseParser()
    validator      = HallucinationValidator()

    # ── 5. tools ──────────────────────────────
    print("\n[main] initialising tools ...")
    geo_filter = GeoFilter()
    dispatcher = None   # wired after broker connects

    # ── 6. agents ─────────────────────────────
    print("\n[main] initialising agents ...")

    proactive_agent = ProactiveAgent(
        world_model     = world_model,
        indexer         = indexer,
        dashboard_state = dashboard_state,
    )

    reactive_agent = ReactiveAgent(
        world_model     = world_model,
        geo_filter      = geo_filter,
        resource_filter = None,          # now handled internally
        retriever       = retriever,
        prompt_builder  = prompt_builder,
        llm_client      = llm_client,
        response_parser = parser,
        validator       = validator,
        dispatcher      = dispatcher,
        dashboard_state = dashboard_state,
    )

    # ── 7. MQTT ───────────────────────────────
    print("\n[main] connecting to MQTT broker ...")
    event_router = EventRouter(world_model, reactive_agent, proactive_agent)
    broker       = BrokerListener(event_router)
    broker.start()

    # wire dispatcher with real MQTT client
    dispatcher = Dispatcher(broker.get_client(), world_model)
    reactive_agent.dispatcher = dispatcher

    # start proactive background loop
    proactive_agent.start()

    # ── 8. Flask dashboard ────────────────────
    print("\n[main] starting dashboard ...")
    app = create_flask_app(dashboard_state, world_model)
    flask_thread = threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=5050, debug=False, use_reloader=False),
        daemon=True
    )
    flask_thread.start()
    print("[main] dashboard → http://localhost:5050")

    print("\n" + "=" * 50)
    print("  edge server ready")
    print("  dashboard → http://localhost:5050")
    print("=" * 50 + "\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[main] server stopped")


if __name__ == "__main__":
    main()