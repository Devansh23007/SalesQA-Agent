from app.core.config import settings
from app.schemas.audit import CriterionStatus, ScorecardDefinition
from app.schemas.transcript import CanonicalTranscript, SourceType, SpeakerRole, TranscriptSegment
from app.services import auditing


def test_evaluate_downgrades_unverified_quote_instead_of_failing(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_model", "test-model")
    monkeypatch.setattr(settings, "llm_api_key", "test-key")

    transcript = CanonicalTranscript(
        call_id="call-1",
        source_type=SourceType.transcript,
        segments=[
            TranscriptSegment(
                segment_id="SEG_0001",
                speaker_role=SpeakerRole.sales_rep,
                text="Hello, this is Alex. I will send the quote tomorrow.",
                start_seconds=0.0,
                end_seconds=4.5,
            )
        ],
    )
    scorecard = ScorecardDefinition.model_validate({
        "name": "Test",
        "total_points": 20,
        "criteria": [
            {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10},
            {"id": "closing", "name": "Closing", "description": "Next steps", "maximum": 10},
        ],
    })

    def fake_llm_json(prompt: str):
        return {
            "criteria": [
                {
                    "criterion_id": "opening",
                    "name": "Opening",
                    "score": 9,
                    "maximum": 10,
                    "status": "assessed",
                    "explanation": "Clear greeting.",
                    "evidence": [{"excerpt": "“Hello, this is Alex.”", "segment_ids": ["SEG_0001"]}],
                    "source_ids": ["unknown-source"],
                },
                {
                    "criterion_id": "closing",
                    "name": "Closing",
                    "score": 8,
                    "maximum": 10,
                    "status": "assessed",
                    "explanation": "Proposed follow-up.",
                    "evidence": [{"excerpt": "Paraphrased quote not in transcript", "segment_ids": ["SEG_0001"], "explanation": "Follow-up"}],
                    "source_ids": [],
                },
            ],
            "potential_compliance_flags": [],
        }, {"input_tokens": 100, "output_tokens": 50}

    monkeypatch.setattr(auditing, "_llm_json", fake_llm_json)

    result = auditing.evaluate(transcript, "card-1", 1, scorecard, retrieved=[])

    opening, closing = result.criteria
    assert opening.status == CriterionStatus.assessed
    assert opening.score == 9
    assert opening.source_ids == []
    assert closing.status == CriterionStatus.insufficient_evidence
    assert closing.score is None
    assert closing.evidence == []
    assert result.overall_score == 90.0
    assert result.denominator == 10.0


def test_evaluate_retries_once_on_incomplete_llm_response(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_model", "test-model")
    monkeypatch.setattr(settings, "llm_api_key", "test-key")

    transcript = CanonicalTranscript(
        call_id="call-2",
        source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="SEG_0001", speaker_role=SpeakerRole.sales_rep, text="Hello, this is Alex.")],
    )
    scorecard = ScorecardDefinition.model_validate({
        "name": "Test",
        "total_points": 10,
        "criteria": [{"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10}],
    })
    calls = {"count": 0}

    def flaky_llm(prompt: str):
        calls["count"] += 1
        if calls["count"] == 1:
            return {"criteria": []}, {"input_tokens": 50, "output_tokens": 10}
        return {
            "criteria": [{
                "criterion_id": "opening", "name": "Opening", "score": 9, "maximum": 10,
                "status": "assessed", "explanation": "Clear greeting.",
                "evidence": [{"excerpt": "Hello, this is Alex.", "segment_ids": ["SEG_0001"]}],
                "source_ids": [],
            }],
            "potential_compliance_flags": [],
        }, {"input_tokens": 60, "output_tokens": 30}

    monkeypatch.setattr(auditing, "_llm_json", flaky_llm)
    result = auditing.evaluate(transcript, "card-1", 1, scorecard, retrieved=[])
    assert calls["count"] == 2
    assert result.overall_score == 90.0
    assert result.input_tokens == 110
    assert result.output_tokens == 40
