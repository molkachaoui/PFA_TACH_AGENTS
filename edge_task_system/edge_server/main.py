# edge_server/main.py
# ─────────────────────────────────────────────
# Entry point for the edge server.
# Instantiates all components in dependency
# order and starts both agent loops.
#
# Startup order:
#   1. memory layer
#   2. RAG pipeline
#   3. LLM layer
#   4. tools
#   5. agents
#   6. MQTT listener (last — starts message flow)
# ─────────────────────────────────────────────

import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

# ── memory ────────────────────────────────────
from edge_server.memory.shared_memory    import SharedMemory
from edge_server.memory.affinity_table   import AffinityTable
from edge_server.memory.reliability_index import ReliabilityIndex
from edge_server.memory.anomaly_store    import AnomalyStore

# ── rag ───────────────────────────────────────
from edge_server.rag.embedder     import Embedder
from edge_server.rag.vector_store import VectorStore
from edge_server.rag.indexer      import Indexer
from edge_server.rag.retriever    import Retriever

# ── llm ───────────────────────────────────────
from edge_server.llm.llm_client             import LLMClient
from edge_server.llm.prompt_builder         import PromptBuilder
from edge_server.llm.response_parser        import ResponseParser
from edge_server.llm.hallucination_validator import HallucinationValidator

# ── tools ─────────────────────────────────────
from edge_server.tools.geo_filter       import GeoFilter
from edge_server.tools.resource_filter  import ResourceFilter
from edge_server.tools.memory_reader    import MemoryReader
from edge_server.tools.rag_retriever    import RAGRetriever
from edge_server.tools.dispatcher       import Dispatcher

# ── agents ────────────────────────────────────
from edge_server.agents.reactive_agent  import ReactiveAgent
from edge_server.agents.proactive_agent import ProactiveAgent

# ── mqtt ──────────────────────────────────────
from edge_server.mqtt.event_router    import EventRouter
from edge_server.mqtt.broker_listener import BrokerListener


def main():
    print("=" * 50)
    print("  edge server starting")
    print("=" * 50)

    # ── 1. memory ─────────────────────────────
    print("\n[main] initialising memory layer ...")
    shared_memory     = SharedMemory()
    affinity_table    = AffinityTable()
    reliability_index = ReliabilityIndex()
    anomaly_store     = AnomalyStore()

    # ── 2. RAG pipeline ───────────────────────
    print("\n[main] initialising RAG pipeline ...")
    embedder     = Embedder()
    vector_store = VectorStore()
    indexer      = Indexer(embedder, vector_store)
    retriever    = Retriever(embedder, vector_store)

    # bootstrap RAG with seed data on first run
    indexer.bootstrap_from_seed()

    # ── 3. LLM layer ──────────────────────────
    print("\n[main] initialising LLM layer ...")
    llm_client  = LLMClient()
    prompt_builder = PromptBuilder()
    parser      = ResponseParser()
    validator   = HallucinationValidator()

    # ── 4. tools ──────────────────────────────
    print("\n[main] initialising tools ...")
    geo_filter      = GeoFilter()
    resource_filter = ResourceFilter()
    memory_reader   = MemoryReader(
        shared_memory, affinity_table, reliability_index, anomaly_store
    )
    rag_retriever   = RAGRetriever(retriever)

    # dispatcher needs MQTT client — set after broker connects
    # placeholder until broker_listener is ready
    dispatcher = None

    # ── 5. agents ─────────────────────────────
    print("\n[main] initialising agents ...")

    proactive_agent = ProactiveAgent(
        shared_memory, anomaly_store,
        affinity_table, reliability_index, indexer
    )

    reactive_agent = ReactiveAgent(
        shared_memory   = shared_memory,
        geo_filter      = geo_filter,
        resource_filter = resource_filter,
        memory_reader   = memory_reader,
        retriever       = rag_retriever,
        prompt_builder  = prompt_builder,
        llm_client      = llm_client,
        response_parser = parser,
        validator       = validator,
        dispatcher      = dispatcher,   # updated below
        indexer         = indexer,
        affinity_table  = affinity_table,
        reliability_index = reliability_index
    )

    # ── 6. MQTT ───────────────────────────────
    print("\n[main] connecting to MQTT broker ...")

    event_router = EventRouter(shared_memory, reactive_agent, proactive_agent)
    broker       = BrokerListener(event_router)
    broker.start()

    # now wire dispatcher with real MQTT client
    dispatcher = Dispatcher(broker.get_client(), shared_memory)
    reactive_agent.dispatcher = dispatcher

    # ── start proactive loop ──────────────────
    proactive_agent.start()

    print("\n" + "=" * 50)
    print("  edge server ready")
    print("  waiting for edge reports and tasks ...")
    print("=" * 50 + "\n")

    # keep main thread alive
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[main] server stopped")


if __name__ == "__main__":
    main()