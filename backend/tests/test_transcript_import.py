import pytest
from fastapi import HTTPException

from app.schemas.transcript import SpeakerRole
from app.services.transcript_import import parse_transcript


def test_txt_import_preserves_unknown_role_and_missing_timestamps():
    transcript = parse_transcript("call.txt", b"Speaker 7: Hello there\nCustomer: I need help")
    assert len(transcript.segments) == 2
    assert transcript.segments[0].speaker_role == SpeakerRole.unknown
    assert transcript.segments[0].start_seconds is None
    assert transcript.segments[1].speaker_role == SpeakerRole.customer


def test_csv_import_maps_explicit_role_and_timestamps():
    transcript = parse_transcript("call.csv", b"speaker,text,start,end\nsales_rep,Hello,0,1.25\n")
    segment = transcript.segments[0]
    assert segment.speaker_role == SpeakerRole.sales_rep
    assert segment.start_seconds == 0
    assert segment.end_seconds == 1.25


def test_ambiguous_txt_fails_with_actionable_message():
    with pytest.raises(HTTPException, match="explicit 'Speaker: text'"):
        parse_transcript("call.txt", b"This line has no label")


def test_bad_time_range_is_rejected():
    with pytest.raises(HTTPException):
        parse_transcript("call.json", b'{"segments":[{"segment_id":"s1","speaker_role":"unknown","start_seconds":4,"end_seconds":2,"text":"hello"}]}')
