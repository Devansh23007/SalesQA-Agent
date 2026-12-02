from app.core.config import settings
from app.schemas.audit import ScorecardDefinition
from app.schemas.transcript import CanonicalTranscript, SourceType, SpeakerRole, TranscriptSegment
from app.services import workflow


def test_workflow_persists_each_node_completion(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "none")
    monkeypatch.setattr(workflow, "retrieve", lambda query, limit=5: [])
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="seg-1", speaker_role=SpeakerRole.sales_rep,
            speaker_label="Sales Rep", text="Hello, how can I help?")])
    scorecard = ScorecardDefinition.model_validate({"name": "Test", "total_points": 10, "criteria": [
        {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10}]})
    states = []

    result, feedback, sources, flags = workflow.run_audit_workflow(
        transcript, "card-1", 1, scorecard, on_node=lambda name, state: states.append((name, state)))

    assert states == [(name, "completed") for name in
                      ("normalize", "retrieve", "audit", "validate", "compliance", "feedback")]
    assert result.criteria[0].status.value == "insufficient_evidence"
    assert result.overall_score is None
    assert feedback
    assert sources == []
    assert flags == []
