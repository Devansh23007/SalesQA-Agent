from typing import TypedDict
from collections.abc import Callable

from langgraph.graph import END, START, StateGraph

from app.rag.store import retrieve
from app.schemas.audit import AuditResult, ScorecardDefinition
from app.schemas.transcript import CanonicalTranscript
from app.services.auditing import evaluate, without_provider
from app.services.feedback import build_feedback
from app.services.scoring import calculate_overall
from app.services.compliance import evaluate_rules


class AuditState(TypedDict, total=False):
    transcript: CanonicalTranscript
    scorecard_id: str
    version: int
    definition: ScorecardDefinition
    sources: list[dict]
    result: AuditResult
    feedback: dict
    rules: list[dict]
    flags: list[dict]


def normalize(state: AuditState) -> AuditState:
    return {"transcript": CanonicalTranscript.model_validate(state["transcript"]), "sources": []}


def retrieval(state: AuditState) -> AuditState:
    query = " ".join(segment.text for segment in state["transcript"].segments)[:4000]
    try:
        sources = retrieve(query, limit=8) if query else []
    except Exception:
        sources = []
    return {"sources": sources}


def auditing(state: AuditState) -> AuditState:
    try:
        result = evaluate(state["transcript"], state["scorecard_id"], state["version"], state["definition"], state.get("sources", []))
    except RuntimeError as exc:
        if "not configured" not in str(exc):
            raise
        result = without_provider(state["transcript"], state["scorecard_id"], state["version"], state["definition"])
    return {"result": result}


def validation(state: AuditState) -> AuditState:
    return {"result": calculate_overall(state["result"])}


def compliance(state: AuditState) -> AuditState:
    return {"flags": evaluate_rules(state["transcript"], state.get("rules", []))}


def coaching(state: AuditState) -> AuditState:
    return {"feedback": build_feedback(state["result"])}


builder = StateGraph(AuditState)
for name, node in [("normalize", normalize), ("retrieve", retrieval), ("audit", auditing), ("validate", validation), ("compliance", compliance), ("feedback", coaching)]:
    builder.add_node(name, node)
builder.add_edge(START, "normalize")
builder.add_edge("normalize", "retrieve")
builder.add_edge("retrieve", "audit")
builder.add_edge("audit", "validate")
builder.add_edge("validate", "compliance")
builder.add_edge("compliance", "feedback")
builder.add_edge("feedback", END)
audit_graph = builder.compile()


def run_audit_workflow(transcript: CanonicalTranscript, scorecard_id: str, version: int, definition: ScorecardDefinition,
                       on_node: Callable[[str], None] | None = None, rules: list[dict] | None = None):
    state: AuditState = {"transcript": transcript, "scorecard_id": scorecard_id, "version": version,
                         "definition": definition, "rules": rules or []}
    for update in audit_graph.stream(state, stream_mode="updates"):
        for node_name, delta in update.items():
            state.update(delta)
            if on_node:
                on_node(node_name)
    return state["result"], state["feedback"], state.get("sources", []), state.get("flags", [])
