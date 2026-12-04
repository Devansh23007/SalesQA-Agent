from app.core.config import settings
from app.schemas.audit import AuditResult, CriterionResult, CriterionStatus, Evidence
from app.services import auditing, feedback


def test_build_feedback_passes_system_and_user_args_and_verifies_quote(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "llm_model", "test-model")
    monkeypatch.setattr(settings, "llm_api_key", "test-key")

    seen_args = []

    def fake_llm_json(system_instruction: str, user_content: str):
        seen_args.append((system_instruction, user_content))
        return {
            "next_actions": {
                "Closing": {
                    "action": "Propose a specific calendar date and time for the follow-up.",
                    "supporting_evidence": "I will follow up soon.",
                },
                "Opening": {
                    "action": "Should be ignored because quote is fabricated.",
                    "supporting_evidence": "Not in transcript",
                },
            }
        }, {"input_tokens": 40, "output_tokens": 25}

    monkeypatch.setattr(auditing, "_llm_json", fake_llm_json)

    result = AuditResult(
        call_id="c1",
        scorecard_id="sc1",
        scorecard_version=1,
        overall_score=50.0,
        denominator=20.0,
        provider="groq",
        criteria=[
            CriterionResult(
                criterion_id="closing",
                name="Closing",
                score=5.0,
                maximum=10.0,
                status=CriterionStatus.assessed,
                explanation="Vague close.",
                evidence=[Evidence(excerpt="I will follow up soon.", segment_ids=["SEG_0001"])],
            ),
            CriterionResult(
                criterion_id="opening",
                name="Opening",
                score=5.0,
                maximum=10.0,
                status=CriterionStatus.assessed,
                explanation="Missing company name.",
                evidence=[Evidence(excerpt="Hello there.", segment_ids=["SEG_0001"])],
            ),
        ],
    )

    out, usage, latency_ms = feedback.build_feedback_with_metrics(result)

    assert len(seen_args) == 1
    assert "sales coaching assistant" in seen_args[0][0].lower()
    assert "I will follow up soon." in seen_args[0][1]
    assert usage == {"input_tokens": 40, "output_tokens": 25}
    assert latency_ms >= 0

    by_name = {item["criterion"]: item for item in out["improvements"]}
    assert by_name["Closing"]["next_action"] == "Propose a specific calendar date and time for the follow-up."
    assert by_name["Closing"]["coaching_evidence"] == "I will follow up soon."
    assert "coaching_evidence" not in by_name["Opening"]
