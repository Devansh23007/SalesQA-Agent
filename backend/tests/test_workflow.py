from app.core.config import settings
from app.schemas.audit import AuditResult, PotentialComplianceFinding, ScorecardDefinition
from app.schemas.transcript import CanonicalTranscript, SourceType, SpeakerRole, TranscriptSegment
from app.services import workflow


def test_workflow_persists_each_node_completion(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "none")
    monkeypatch.setattr(workflow, "retrieve", lambda query, owner_id, limit=5: [])
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="seg-1", speaker_role=SpeakerRole.sales_rep,
            speaker_label="Sales Rep", text="Hello, how can I help?")])
    scorecard = ScorecardDefinition.model_validate({"name": "Test", "total_points": 10, "criteria": [
        {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10}]})
    states = []

    result, feedback, sources, flags = workflow.run_audit_workflow(
        transcript, "card-1", 1, scorecard, owner_id="owner-1", on_node=lambda name, state: states.append((name, state)))

    assert states == [(name, "completed") for name in
                      ("normalize", "retrieve", "audit", "validate", "compliance", "feedback")]
    assert result.criteria[0].status.value == "insufficient_evidence"
    assert result.overall_score is None
    assert feedback
    assert sources == []
    assert flags == []


def test_workflow_keeps_evidence_validated_model_compliance_flag():
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="s1", speaker_role=SpeakerRole.sales_rep,
            text="Refund policy applies. The refund is guaranteed today.")])
    result = AuditResult(call_id="call-1", scorecard_id="card-1", scorecard_version=1,
        overall_score=8, denominator=10, provider="groq", criteria=[], potential_compliance_flags=[
            PotentialComplianceFinding(rule_id="refund-claim", severity="high", excerpt="refund is guaranteed",
                segment_ids=["s1"], explanation="The statement exceeds the configured policy.")])
    state = {"transcript": transcript, "result": result,
        "rules": [{"id":"refund-claim","name":"Refund promise","severity":"high",
                   "required_phrase":"Refund policy applies"}]}

    flags = workflow.compliance(state)["flags"]

    assert len(flags) == 1
    assert flags[0]["status"] == "potential"
    assert flags[0]["evidence"]["excerpt"] == "refund is guaranteed"
    assert flags[0]["evidence"]["model_identified"] is True


def test_workflow_marks_retrieve_degraded_when_rag_fails(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "none")

    def boom(query, owner_id, limit=5):
        raise RuntimeError("chroma offline")

    monkeypatch.setattr(workflow, "retrieve", boom)
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="seg-1", speaker_role=SpeakerRole.sales_rep,
            speaker_label="Sales Rep", text="Hello, how can I help?")])
    scorecard = ScorecardDefinition.model_validate({"name": "Test", "total_points": 10, "criteria": [
        {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10}]})
    states = []

    _, _, sources, _ = workflow.run_audit_workflow(
        transcript, "card-1", 1, scorecard, owner_id="owner-1", on_node=lambda name, state: states.append((name, state)))

    assert sources == []
    assert ("retrieve", "degraded") in states
    assert ("feedback", "completed") in states


def test_workflow_sets_retrieval_warning_and_coverage_on_result(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "none")
    monkeypatch.setattr(workflow, "retrieve", lambda query, owner_id, limit=5: (_ for _ in ()).throw(RuntimeError("chroma down")))
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="seg-1", speaker_role=SpeakerRole.sales_rep, text="Hello")])
    scorecard = ScorecardDefinition.model_validate({"name": "Test", "total_points": 10, "criteria": [
        {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10}]})

    result, _, _, _ = workflow.run_audit_workflow(transcript, "card-1", 1, scorecard, owner_id="owner-1")
    assert result.retrieval_warning is not None
    assert result.total_possible == 10.0
    assert result.coverage_percent == 0.0


def test_workflow_retrieval_queries_per_criterion_and_deduplicates(monkeypatch):
    queries_seen = []

    def fake_retrieve(query, owner_id, limit=5):
        queries_seen.append(query)
        return [{"document_id": "doc-1", "page": 1, "text": "Approved SOP passage", "relevance": 0.9}]

    monkeypatch.setattr(workflow, "retrieve", fake_retrieve)
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="seg-1", speaker_role=SpeakerRole.sales_rep, text="Hello")])
    scorecard = ScorecardDefinition.model_validate({"name": "Test", "total_points": 20, "criteria": [
        {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10},
        {"id": "closing", "name": "Closing", "description": "Next steps", "maximum": 10},
    ]})

    out = workflow.retrieval({"transcript": transcript, "definition": scorecard, "owner_id": "owner-1"})
    assert len(queries_seen) == 3
    assert len(out["sources"]) == 1
