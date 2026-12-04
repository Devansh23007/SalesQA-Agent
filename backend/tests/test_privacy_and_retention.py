from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import current_user
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Audit, Call, ComplianceFlag, ProcessingJob, ReviewEvent, Scorecard, User
from app.schemas.transcript import CanonicalTranscript, SourceType, SpeakerRole, TranscriptSegment
from app.services.privacy import redact_pii, redact_transcript


def test_redact_pii_masks_email_phone_ssn_and_card():
    text = "Contact john.doe@example.com or +1 (415) 555-0199, SSN 123-45-6789, card 4111 1111 1111 1111."
    masked = redact_pii(text)
    assert "john.doe@example.com" not in masked
    assert "555-0199" not in masked
    assert "123-45-6789" not in masked
    assert "4111" not in masked
    assert "[REDACTED_EMAIL]" in masked
    assert "[REDACTED_PHONE]" in masked
    assert "[REDACTED_SSN]" in masked
    assert "[REDACTED_CARD]" in masked


def test_redact_indian_spaced_phone_without_masking_arbitrary_order_number():
    masked = redact_pii("Call me at 98765 43210. Order reference 12345678901234.")
    assert "98765 43210" not in masked
    assert "[REDACTED_PHONE]" in masked
    assert "12345678901234" in masked
    assert "[REDACTED_CARD]" not in masked


def test_redact_transcript_preserves_original_and_masks_copy():
    transcript = CanonicalTranscript(
        call_id="c1",
        source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="s1", speaker_role=SpeakerRole.customer, text="Email me at alice@corp.io")],
    )
    redacted = redact_transcript(transcript)
    assert transcript.segments[0].text == "Email me at alice@corp.io"
    assert redacted.segments[0].text == "Email me at [REDACTED_EMAIL]"


def test_user_soft_deletes_call_without_destroying_review_history(tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = Session()
    admin = User(email="admin@example.test", full_name="Admin", password_hash="x")
    db.add(admin)
    db.commit()

    audio_file = tmp_path / "call.wav"
    audio_file.write_bytes(b"RIFF")
    call = Call(owner_id=admin.id, source_type="audio", source_path=str(audio_file), transcript_json="{}")
    card = Scorecard(owner_id=admin.id, name="Card", version=1, definition_json="{}")
    db.add_all([call, card])
    db.flush()
    job = ProcessingJob(owner_id=admin.id, call_id=call.id, job_type="audit", status="completed", stage="awaiting_review")
    db.add(job)
    db.flush()
    audit = Audit(owner_id=admin.id, call_id=call.id, processing_job_id=job.id, scorecard_id=card.id, scorecard_version=1, result_json="{}")
    db.add(audit)
    db.flush()
    flag = ComplianceFlag(audit_id=audit.id, severity="low", evidence_json="{}")
    event = ReviewEvent(audit_id=audit.id, reviewer_id=admin.id, event_type="approved")
    db.add_all([flag, event])
    db.commit()
    call_id, audit_id, job_id, flag_id, event_id = call.id, audit.id, job.id, flag.id, event.id

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[current_user] = lambda: admin
    try:
        client = TestClient(app)
        resp = client.delete(f"/api/v1/calls/{call_id}")
        assert resp.status_code == 204
        db.expire_all()
        assert db.get(Call, call_id).deleted_at is not None
        assert db.get(Audit, audit_id) is not None
        assert db.get(ProcessingJob, job_id) is not None
        assert db.get(ComplianceFlag, flag_id) is not None
        assert db.get(ReviewEvent, event_id) is not None
        assert audio_file.exists()
        assert client.get(f"/api/v1/calls/{call_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
        db.close()
