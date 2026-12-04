import logging
from typing import TypedDict
from collections.abc import Callable

from langgraph.graph import END, START, StateGraph

from app.rag.store import retrieve
from app.schemas.audit import AuditResult, ScorecardDefinition
from app.schemas.transcript import CanonicalTranscript
from app.core.config import settings
from app.services.auditing import evaluate, without_provider
from app.services.feedback import build_feedback_with_metrics
from app.services.scoring import calculate_overall
from app.services.compliance import evaluate_rules

logger = logging.getLogger(__name__)


class AuditState(TypedDict, total=False):
    transcript: CanonicalTranscript
    scorecard_id: str
    version: int
    owner_id: str
    definition: ScorecardDefinition
    sources: list[dict]
    retrieval_error: str | None
    result: AuditResult
    feedback: dict
    rules: list[dict]
    flags: list[dict]


def normalize(state: AuditState) -> AuditState:
    return {"transcript": CanonicalTranscript.model_validate(state["transcript"]), "sources": [], "retrieval_error": None}


def retrieval(state: AuditState) -> AuditState:
    definition = state.get("definition")
    queries = []
    if definition and getattr(definition, "criteria", None):
        queries.extend(f"{criterion.name}: {criterion.description}" for criterion in definition.criteria[:8])
    window_words = []
    for segment in state["transcript"].segments:
        window_words.extend(segment.text.split())
    for start in range(0, len(window_words), 80):
        window = " ".join(window_words[start:start + 80])
        if window:
            queries.append(window)
        if len(queries) >= 12:
            break
    if not queries:
        return {"sources": [], "retrieval_error": None}
    seen: set[tuple] = set()
    merged: list[dict] = []
    try:
        for index, query in enumerate(queries):
            per_query_limit = 2
            for item in retrieve(query, owner_id=state["owner_id"], limit=per_query_limit):
                dedup_key = (item.get("document_id"), item.get("page"), (item.get("text") or "")[:80])
                if dedup_key not in seen:
                    seen.add(dedup_key)
                    merged.append(item)
        merged.sort(key=lambda item: item.get("relevance", 0), reverse=True)
        return {"sources": merged[:10], "retrieval_error": None}
    except Exception as exc:
        logger.warning("RAG retrieval failed (%s); continuing audit without knowledge sources", type(exc).__name__, exc_info=True)
        return {"sources": [], "retrieval_error": f"Knowledge retrieval unavailable ({type(exc).__name__})."}


def auditing(state: AuditState) -> AuditState:
    if settings.llm_provider == "none":
        result = without_provider(state["transcript"], state["scorecard_id"], state["version"], state["definition"])
    else:
        result = evaluate(state["transcript"], state["scorecard_id"], state["version"],
                          state["definition"], state.get("sources", []), state.get("rules", []))
    return {"result": result}


def validation(state: AuditState) -> AuditState:
    validated = calculate_overall(state["result"])
    validated.retrieval_warning = state.get("retrieval_error")
    return {"result": validated}


def compliance(state: AuditState) -> AuditState:
    deterministic = evaluate_rules(state["transcript"], state.get("rules", []))
    already_flagged = {flag["rule_id"] for flag in deterministic}
    model_flags = [{"rule_id": finding.rule_id, "severity": finding.severity, "status": "potential",
        "evidence": {"excerpt": finding.excerpt, "segment_ids": finding.segment_ids,
                     "description": finding.explanation, "model_identified": True}}
        for finding in state["result"].potential_compliance_flags if finding.rule_id not in already_flagged]
    return {"flags": deterministic + model_flags}


def coaching(state: AuditState) -> AuditState:
    feedback, usage, fb_latency_ms = build_feedback_with_metrics(state["result"])
    result = state["result"]
    if fb_latency_ms:
        result.latency_ms = (result.latency_ms or 0) + fb_latency_ms
    if usage:
        in_tok = usage.get("input_tokens", 0)
        out_tok = usage.get("output_tokens", 0)
        result.input_tokens = (result.input_tokens or 0) + in_tok
        result.output_tokens = (result.output_tokens or 0) + out_tok
        if settings.llm_input_cost_per_million is not None and settings.llm_output_cost_per_million is not None:
            added = (in_tok * settings.llm_input_cost_per_million + out_tok * settings.llm_output_cost_per_million) / 1_000_000
            result.estimated_cost_usd = round((result.estimated_cost_usd or 0.0) + added, 8)
    return {"feedback": feedback, "result": result}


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
                       owner_id: str, on_node: Callable[[str, str], None] | None = None, rules: list[dict] | None = None):
    state: AuditState = {"transcript": transcript, "scorecard_id": scorecard_id, "version": version,
                         "definition": definition, "owner_id": owner_id, "rules": rules or []}
    node_order = ("normalize", "retrieve", "audit", "validate", "compliance", "feedback")
    completed: set[str] = set()
    try:
        for update in audit_graph.stream(state, stream_mode="updates"):
            for node_name, delta in update.items():
                state.update(delta)
                completed.add(node_name)
                if on_node:
                    node_status = "degraded" if node_name == "retrieve" and state.get("retrieval_error") else "completed"
                    on_node(node_name, node_status)
    except Exception:
        if on_node:
            next_node = next((name for name in node_order if name not in completed), "workflow")
            on_node(next_node, "failed")
        raise
    return state["result"], state["feedback"], state.get("sources", []), state.get("flags", [])
