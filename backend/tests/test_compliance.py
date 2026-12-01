from app.schemas.transcript import CanonicalTranscript, TranscriptSegment, SpeakerRole
from app.services.compliance import evaluate_rules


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
