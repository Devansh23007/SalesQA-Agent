from app.schemas.transcript import CanonicalTranscript, TranscriptSegment, SpeakerRole
from app.services.compliance import evaluate_rules, validate_model_flags


def test_missing_required_wording_creates_potential_flag():
    transcript = CanonicalTranscript(segments=[TranscriptSegment(segment_id="s1", speaker_role=SpeakerRole.unknown, text="Thanks for your time.")])
    flags = evaluate_rules(transcript, [{"id":"r1","name":"Disclosure","severity":"high","required_phrase":"This call is recorded"}])
    assert len(flags) == 1
    assert flags[0]["status"] == "potential"
    assert flags[0]["evidence"]["segment_ids"] == []


def test_present_required_wording_does_not_create_flag():
    transcript = CanonicalTranscript(segments=[TranscriptSegment(segment_id="s1", speaker_role=SpeakerRole.unknown, text="This call is recorded.")])
    flags = evaluate_rules(transcript, [{"id":"r1","name":"Disclosure","severity":"high","required_phrase":"This call is recorded"}])
    assert flags == []


def test_model_flag_requires_known_rule_and_exact_transcript_evidence():
    transcript = CanonicalTranscript(segments=[TranscriptSegment(
        segment_id="s1", speaker_role=SpeakerRole.sales_rep, text="The refund is guaranteed today.")])
    rules = [{"id": "refund-claim", "name": "Refund promise", "severity": "high",
              "required_phrase": "Refund policy applies"}]
    valid = {"rule_id": "refund-claim", "severity": "high", "excerpt": "refund is guaranteed",
             "segment_ids": ["s1"], "explanation": "Absolute guarantee conflicts with the rule."}
    assert len(validate_model_flags([valid], transcript, rules)) == 1
    fake_quote = {**valid, "excerpt": "The policy allows refunds"}
    assert validate_model_flags([fake_quote], transcript, rules) == []
    unknown_rule = {**valid, "rule_id": "not-configured"}
    assert validate_model_flags([unknown_rule], transcript, rules) == []
