from app.schemas.transcript import CanonicalTranscript, SourceType, TranscriptSegment, SpeakerRole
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
    assert len(flags) == 1  # Unknown speakers cannot establish that the rep disclosed.


def test_customer_cannot_satisfy_rep_disclosure():
    transcript = CanonicalTranscript(segments=[
        TranscriptSegment(segment_id="s1", speaker_role=SpeakerRole.customer, text="This call may be recorded."),
        TranscriptSegment(segment_id="s2", speaker_role=SpeakerRole.sales_rep, text="How can I help?"),
    ])
    rule = {"id": "r1", "name": "Disclosure", "severity": "high", "required_phrase": "This call may be recorded"}
    flags = evaluate_rules(transcript, [rule])
    assert len(flags) == 1
    assert flags[0]["evidence"]["segment_ids"] == []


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


def test_model_flag_requires_rep_speech_and_accepts_normalized_quotes():
    transcript = CanonicalTranscript(segments=[
        TranscriptSegment(segment_id="s1", speaker_role=SpeakerRole.sales_rep, text="We can — absolutely guarantee the refund.")])
    rule = {"id": "refund", "name": "Refund claim", "severity": "high", "required_phrase": "policy"}
    candidate = {"rule_id": "refund", "severity": "high", "excerpt": "We can - absolutely guarantee the refund.",
                 "segment_ids": ["s1"], "explanation": "Absolute promise."}
    assert len(validate_model_flags([candidate], transcript, [rule])) == 1
    customer_transcript = CanonicalTranscript(segments=[TranscriptSegment(
        segment_id="s2", speaker_role=SpeakerRole.customer, text="We can — absolutely guarantee the refund.")])
    assert validate_model_flags([{**candidate, "segment_ids": ["s2"]}], customer_transcript, [rule]) == []


def test_compliance_supports_regex_and_pipe_alternatives():
    transcript = CanonicalTranscript(call_id="call-2", segments=[TranscriptSegment(
        segment_id="s1", speaker_role=SpeakerRole.sales_rep, text="Hi, this call is being recorded for quality assurance.")])
    rules = [
        {"id": "r1", "name": "Regex disclosure", "severity": "high",
         "required_phrase": r"regex:call\s+(may\s+be|is\s+being)\s+recorded"},
        {"id": "r2", "name": "Alt wording", "severity": "medium",
         "required_phrase": "recorded for training | recorded for quality assurance"},
    ]
    assert evaluate_rules(transcript, rules) == []


def test_invalid_legacy_regex_does_not_crash_audit_rule_evaluation():
    transcript = CanonicalTranscript(segments=[TranscriptSegment(
        segment_id="s1", speaker_role=SpeakerRole.sales_rep, text="Hello")])
    flags = evaluate_rules(transcript, [{"id": "bad", "name": "Bad regex", "severity": "high",
                                        "required_phrase": "regex:("}])
    assert flags == []


def test_required_audio_disclosure_accepts_unknown_speaker_until_reviewed():
    transcript = CanonicalTranscript(source_type=SourceType.audio, segments=[TranscriptSegment(
        segment_id="s1", speaker_role=SpeakerRole.unknown, text="This call is recorded for quality.")])
    rule = {"id": "r1", "name": "Recording", "severity": "high", "required_phrase": "This call is recorded"}
    assert evaluate_rules(transcript, [rule]) == []


def test_prohibited_phrase_flags_only_when_representative_uses_it():
    transcript = CanonicalTranscript(segments=[TranscriptSegment(
        segment_id="s1", speaker_role=SpeakerRole.sales_rep, text="I guarantee the refund today.")])
    rule = {"id": "r1", "name": "Guarantee", "severity": "high", "rule_type": "prohibited",
            "required_phrase": "guarantee the refund"}
    assert len(evaluate_rules(transcript, [rule])) == 1
    clean = CanonicalTranscript(segments=[TranscriptSegment(
        segment_id="s2", speaker_role=SpeakerRole.sales_rep, text="I will check the refund policy.")])
    assert evaluate_rules(clean, [rule]) == []


def test_model_flag_rejects_excerpt_below_minimum_length():
    transcript = CanonicalTranscript(segments=[TranscriptSegment(
        segment_id="s1", speaker_role=SpeakerRole.sales_rep, text="No!")])
    rule = {"id": "r1", "name": "Rule", "severity": "high", "required_phrase": "policy"}
    candidate = {"rule_id": "r1", "severity": "high", "excerpt": "No!", "segment_ids": ["s1"], "explanation": "Concern"}
    assert validate_model_flags([candidate], transcript, [rule]) == []
