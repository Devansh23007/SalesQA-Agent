import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import current_user
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Audit, Call, ProcessingJob, Scorecard, TranscriptRevision, User, UserRole
from app.schemas.transcript import CanonicalTranscript, SourceType, TranscriptSegment, SpeakerRole
from app.workers import tasks


@pytest.fixture
def audit_api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with TestingSession() as db:
            yield db

    admin = User(id="admin-1", email="admin@example.test", full_name="Admin", password_hash="hash", role=UserRole.admin)
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="seg-1", speaker_role=SpeakerRole.sales_rep,
            speaker_label="Sales Rep", text="Hello, how can I help?")])
    call = Call(id="call-1", source_type="transcript", transcript_json=transcript.model_dump_json())
    definition = json.dumps({"name": "Test Card", "total_points": 10, "criteria": [
        {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10}]})
    card_one = Scorecard(id="card-1", name="Test Card", version=1, is_active=True, definition_json=definition)
    card_two = Scorecard(id="card-2", name="Other Card", version=1, is_active=True,
                         definition_json=definition.replace("Test Card", "Other Card"))
    with TestingSession() as db:
        db.add_all([admin, call, card_one, card_two])
        db.commit()

    old_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: admin
    monkeypatch.setattr(tasks.run_audit_job, "delay", lambda job_id: SimpleNamespace(id=f"task-{job_id}"))
    try:
        yield TestClient(app), TestingSession
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old_overrides)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_audit_request_is_idempotent_and_linked_to_one_job(audit_api):
    client, TestingSession = audit_api
    path = "/api/v1/calls/call-1/audit?scorecard_id=card-1"
    headers = {"Idempotency-Key": "same-user-action"}

    first = client.post(path, headers=headers)
    second = client.post(path, headers=headers)

    assert first.status_code == 202
    assert second.status_code == 200
    assert first.json()["job_id"] == second.json()["job_id"]
    assert first.json()["status"] == "queued"
    with TestingSession() as db:
        assert db.scalar(select(func.count(ProcessingJob.id))) == 1
        assert db.scalar(select(func.count(Audit.id))) == 0


def test_idempotency_key_cannot_be_reused_for_another_scorecard(audit_api):
    client, _ = audit_api
    headers = {"Idempotency-Key": "same-user-action"}
    first = client.post("/api/v1/calls/call-1/audit?scorecard_id=card-1", headers=headers)
    second = client.post("/api/v1/calls/call-1/audit?scorecard_id=card-2", headers=headers)

    assert first.status_code == 202
    assert second.status_code == 409


def test_failed_audit_job_can_be_retried_and_attempt_is_preserved(audit_api):
    client, TestingSession = audit_api
    with TestingSession() as db:
        job = ProcessingJob(call_id="call-1", job_type="audit", status="failed", stage="failed",
            scorecard_id="card-1", scorecard_version=1, idempotency_key="retry-me",
            request_fingerprint="f" * 64, attempt_count=2, retryable=True, error_message="temporary provider issue")
        db.add(job)
        db.commit()
        job_id = job.id

    response = client.post(f"/api/v1/jobs/{job_id}/retry")
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    with TestingSession() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "queued"
        assert job.attempt_count == 2
        assert job.error_message is None


def test_transcript_correction_is_versioned_and_auditable(audit_api):
    client, TestingSession = audit_api
    payload = {"call_id": "call-1", "source_type": "transcript", "segments": [
        {"segment_id": "seg-1", "speaker_role": "sales_rep", "speaker_label": "Sales Rep",
         "text": "Corrected greeting"}]}
    response = client.put("/api/v1/calls/call-1/transcript?note=Speaker%20and%20wording%20correction", json=payload)
    assert response.status_code == 200
    assert response.json()["transcript_revision"] == 2
    with TestingSession() as db:
        call = db.get(Call, "call-1")
        revision = db.query(TranscriptRevision).filter_by(call_id="call-1").one()
        assert call.transcript_revision == 2
        assert CanonicalTranscript.model_validate_json(revision.transcript_json).segments[0].text == "Hello, how can I help?"
        assert CanonicalTranscript.model_validate_json(call.transcript_json).segments[0].text == "Corrected greeting"


def test_edited_transcript_cannot_reuse_an_idempotency_key(audit_api):
    client, TestingSession = audit_api
    headers = {"Idempotency-Key": "same-request"}
    path = "/api/v1/calls/call-1/audit?scorecard_id=card-1"
    assert client.post(path, headers=headers).status_code == 202
    payload = {"call_id": "call-1", "source_type": "transcript", "segments": [
        {"segment_id": "seg-1", "speaker_role": "sales_rep", "text": "Corrected greeting"}]}
    assert client.put("/api/v1/calls/call-1/transcript?note=fix", json=payload).status_code == 200
    assert client.post(path, headers=headers).status_code == 409


def test_stale_audit_cannot_be_approved_after_transcript_correction(audit_api):
    client, TestingSession = audit_api
    result = {"call_id": "call-1", "scorecard_id": "card-1", "scorecard_version": 1,
        "overall_score": 8.0, "denominator": 10.0, "provider": "test", "criteria": [{
            "criterion_id": "opening", "name": "Opening", "score": 8, "maximum": 10,
            "status": "assessed", "explanation": "Greeting observed", "source_ids": [],
            "evidence": [{"excerpt": "Hello", "segment_ids": ["seg-1"], "explanation": "Greeting"}]}]}
    with TestingSession() as db:
        db.add(Audit(id="audit-1", call_id="call-1", scorecard_id="card-1", scorecard_version=1,
                     transcript_revision=1, result_json=json.dumps(result), sources_json="[]", status="draft"))
        db.commit()
    payload = {"call_id": "call-1", "source_type": "transcript", "segments": [
        {"segment_id": "seg-1", "speaker_role": "sales_rep", "text": "Corrected greeting"}]}
    assert client.put("/api/v1/calls/call-1/transcript?note=fix", json=payload).status_code == 200
    response = client.post("/api/v1/audits/audit-1/review", json={"decision": "approve", "note": "approve"})
    assert response.status_code == 409
