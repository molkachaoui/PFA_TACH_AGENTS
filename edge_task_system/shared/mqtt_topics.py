# shared/mqtt_topics.py
# ─────────────────────────────────────────────
# All MQTT topic strings live here as constants.
# Both edge and server import from this file —
# no raw strings anywhere else in the codebase.
# ─────────────────────────────────────────────

# ── edge → broker (published by simulator) ───
# edge/state/E1  · edge/state/E2  · etc.
EDGE_STATE   = "edge/state/{edge_id}"

# edge/outcome/E1 · published after task finishes
EDGE_OUTCOME = "edge/outcome/{edge_id}"

# ── broker → server (subscribed by server) ───
# wildcard · matches edge/state/E1, edge/state/E2 ...
EDGE_STATE_ALL   = "edge/state/#"

# wildcard · matches edge/outcome/E1 ...
EDGE_OUTCOME_ALL = "edge/outcome/#"

# ── external → server (incoming tasks) ───────
TASK_INCOMING = "tasks/incoming"

# ── server → edge (task assignment) ──────────
# tasks/dispatch/E1 · published by server after LLM decision
TASK_DISPATCH = "tasks/dispatch/{edge_id}"


# ── helper: build a topic string ─────────────
def edge_state(edge_id: str) -> str:
    return EDGE_STATE.format(edge_id=edge_id)

def edge_outcome(edge_id: str) -> str:
    return EDGE_OUTCOME.format(edge_id=edge_id)

def task_dispatch(edge_id: str) -> str:
    return TASK_DISPATCH.format(edge_id=edge_id)