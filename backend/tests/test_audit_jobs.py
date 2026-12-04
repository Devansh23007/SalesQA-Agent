import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import current_user
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import Audit, Call, ComplianceFlag, ComplianceRule, KnowledgeDocument, ProcessingJob, ReviewEvent, Scorecard, TranscriptRevision, User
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

    admin = User(id="admin-1", email="admin@example.test", full_name="Admin", password_hash="hash")
    transcript = CanonicalTranscript(call_id="call-1", source_type=SourceType.transcript,
        segments=[TranscriptSegment(segment_id="seg-1", speaker_role=SpeakerRole.sales_rep,
            speaker_label="Sales Rep", text="Hello, how can I help?")])
    call = Call(id="call-1", owner_id=admin.id, source_type="transcript", transcript_json=transcript.model_dump_json())
    definition = json.dumps({"name": "Test Card", "total_points": 10, "criteria": [
        {"id": "opening", "name": "Opening", "description": "Greeting", "maximum": 10}]})
    card_one = Scorecard(id="card-1", owner_id=admin.id, name="Test Card", version=1, is_active=True, definition_json=definition)
    card_two = Scorecard(id="card-2", owner_id=admin.id, name="Other Card", version=1, is_active=True,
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


def test_daily_audit_limit_is_per_owner(audit_api, monkeypatch):
    from app.api.v1 import audits as audit_routes
    monkeypatch.setattr(audit_routes.settings, "max_audits_per_user_per_day", 1)
    client, _ = audit_api
    first = client.post("/api/v1/calls/call-1/audit?scorecard_id=card-1",
                        headers={"Idempotency-Key": "first-audit"})
    second = client.post("/api/v1/calls/call-1/audit?scorecard_id=card-1",
                         headers={"Idempotency-Key": "second-audit"})
    assert first.status_code == 202
    assert second.status_code == 429
    assert "Daily audit limit" in second.json()["error"]["message"]


def test_other_user_cannot_discover_calls_audits_or_jobs(audit_api):
    client, TestingSession = audit_api
    other = User(id="other-user", email="other@example.test", full_name="Other", password_hash="hash")
    with TestingSession() as db:
        db.add(other)
        job = ProcessingJob(owner_id="admin-1", call_id="call-1", status="queued", stage="queued")
        db.add(job)
        audit = Audit(owner_id="admin-1", call_id="call-1", scorecard_id="card-1", scorecard_version=1,
                      result_json="{}", status="draft")
        document = KnowledgeDocument(owner_id="admin-1", name="private.txt", category="policy", version="1", source_path="")
        rule = ComplianceRule(owner_id="admin-1", name="private rule", category="policy", required_phrase="secret phrase")
        db.add_all([audit, document, rule])
        db.commit()
        flag = ComplianceFlag(audit_id=audit.id, severity="high", evidence_json="{}")
        db.add(flag); db.commit()
        job_id, audit_id, document_id, rule_id, flag_id = job.id, audit.id, document.id, rule.id, flag.id
    app.dependency_overrides[current_user] = lambda: other
    try:
        assert client.get("/api/v1/calls").json() == []
        assert client.get("/api/v1/audits").json() == []
        assert client.get("/api/v1/calls/call-1").status_code == 404
        assert client.get("/api/v1/calls/call-1/audits").status_code == 404
        assert client.delete("/api/v1/calls/call-1").status_code == 404
        assert client.get(f"/api/v1/jobs/{job_id}").status_code == 404
        assert client.post(f"/api/v1/jobs/{job_id}/retry").status_code == 404
        assert client.get(f"/api/v1/audits/{audit_id}").status_code == 404
        assert client.post(f"/api/v1/audits/{audit_id}/review", json={"decision": "reject", "note": "Not my audit"}).status_code == 404
        assert client.get(f"/api/v1/audits/{audit_id}/flags").status_code == 404
        assert client.patch(f"/api/v1/compliance/flags/{flag_id}", json={"decision": "dismissed", "note": "Not mine"}).status_code == 404
        assert client.get("/api/v1/knowledge/documents").json() == []
        assert client.post(f"/api/v1/knowledge/documents/{document_id}/approve").status_code == 404
        assert client.delete(f"/api/v1/knowledge/documents/{document_id}").status_code == 404
        assert client.get("/api/v1/compliance-rules").json() == []
        assert client.patch(f"/api/v1/compliance-rules/{rule_id}", json={"is_active": False}).status_code == 404
        assert client.get("/api/v1/analytics/team").json()["calls_received"] == 0
        assert client.get("/api/v1/analytics/labels").json()["rows"] == []
    finally:
        app.dependency_overrides[current_user] = lambda: User(
            id="admin-1", email="admin@example.test", full_name="Admin", password_hash="hash")


def test_audio_audit_requires_explicit_speaker_assignment(audit_api):
    client, TestingSession = audit_api
    transcript = CanonicalTranscript(call_id="audio-call", source_type=SourceType.audio, segments=[
        TranscriptSegment(segment_id="seg-audio", speaker_role=SpeakerRole.unknown, text="Hello, I can help you today.")])
    with TestingSession() as db:
        db.add(Call(id="audio-call", owner_id="admin-1", source_type="audio", transcript_json=transcript.model_dump_json()))
        db.commit()
    response = client.post("/api/v1/calls/audio-call/audit?scorecard_id=card-1")
    assert response.status_code == 409
    assert "Assign a speaker role" in response.json()["error"]["message"]


def test_failed_audit_job_can_be_retried_and_attempt_is_preserved(audit_api):
    client, TestingSession = audit_api
    with TestingSession() as db:
        job = ProcessingJob(owner_id="admin-1", call_id="call-1", job_type="audit", status="failed", stage="failed",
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
        assert revision.revision == 1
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
        db.add(Audit(id="audit-1", owner_id="admin-1", call_id="call-1", scorecard_id="card-1", scorecard_version=1,
                     transcript_revision=1, result_json=json.dumps(result), sources_json="[]", status="approved",
                     reviewed_overall_score=8))
        db.commit()
    payload = {"call_id": "call-1", "source_type": "transcript", "segments": [
        {"segment_id": "seg-1", "speaker_role": "sales_rep", "text": "Corrected greeting"}]}
    assert client.put("/api/v1/calls/call-1/transcript?note=fix", json=payload).status_code == 200
    with TestingSession() as db:
        assert db.get(Audit, "audit-1").status == "stale"
    response = client.post("/api/v1/audits/audit-1/review", json={"decision": "approve", "note": "approve"})
    assert response.status_code == 409


def test_approval_rejects_audit_without_assessed_score(audit_api):
    client, TestingSession = audit_api
    result = {"call_id": "call-1", "scorecard_id": "card-1", "scorecard_version": 1,
        "overall_score": None, "denominator": 0, "provider": "test", "criteria": [{
            "criterion_id": "opening", "name": "Opening", "score": None, "maximum": 10,
            "status": "insufficient_evidence", "explanation": "No verified evidence", "source_ids": [], "evidence": []}]}
    with TestingSession() as db:
        db.add(Audit(id="audit-no-score", owner_id="admin-1", call_id="call-1", scorecard_id="card-1", scorecard_version=1,
                     transcript_revision=1, result_json=json.dumps(result), sources_json="[]", status="draft"))
        db.commit()
    response = client.post("/api/v1/audits/audit-no-score/review", json={"decision": "approve"})
    assert response.status_code == 422
    with TestingSession() as db:
        assert db.get(Audit, "audit-no-score").status == "draft"


def test_approval_rejects_low_coverage_audit(audit_api):
    client, TestingSession = audit_api
    definition = json.dumps({"name": "Wide Card", "total_points": 100, "criteria": [
        {"id": "small", "name": "Small", "description": "Small criterion", "maximum": 10},
        {"id": "large", "name": "Large", "description": "Large criterion", "maximum": 90}]})
    result = {"call_id": "call-1", "scorecard_id": "card-wide", "scorecard_version": 1,
        "overall_score": 80, "denominator": 10, "total_possible": 100, "coverage_percent": 10,
        "provider": "test", "criteria": [{"criterion_id": "small", "name": "Small", "score": 8,
            "maximum": 10, "status": "assessed", "explanation": "Observed", "source_ids": [],
            "evidence": [{"excerpt": "Hello, how can I help?", "segment_ids": ["seg-1"]}]},
            {"criterion_id": "large", "name": "Large", "score": None, "maximum": 90,
             "status": "not_applicable", "explanation": "Not applicable", "source_ids": [], "evidence": []}]}
    with TestingSession() as db:
        db.add(Scorecard(id="card-wide", owner_id="admin-1", name="Wide Card", version=1, is_active=True, definition_json=definition))
        db.add(Audit(id="audit-low-coverage", owner_id="admin-1", call_id="call-1", scorecard_id="card-wide", scorecard_version=1,
                     transcript_revision=1, result_json=json.dumps(result), sources_json="[]", status="draft"))
        db.commit()
    response = client.post("/api/v1/audits/audit-low-coverage/review", json={"decision": "approve"})
    assert response.status_code == 422
    with TestingSession() as db:
        assert db.get(Audit, "audit-low-coverage").status == "draft"
    acknowledged = client.post("/api/v1/audits/audit-low-coverage/review", json={
        "decision": "approve", "acknowledge_low_coverage": True})
    assert acknowledged.status_code == 200


def test_approval_rejects_unverified_legacy_evidence(audit_api):
    client, TestingSession = audit_api
    result = {"call_id": "call-1", "scorecard_id": "card-1", "scorecard_version": 1,
        "overall_score": 80, "denominator": 10, "provider": "test", "criteria": [{
            "criterion_id": "opening", "name": "Opening", "score": 8, "maximum": 10,
            "status": "assessed", "explanation": "A short quote", "source_ids": [],
            "evidence": [{"excerpt": "I", "segment_ids": ["seg-1"]}]}]}
    with TestingSession() as db:
        db.add(Audit(id="audit-bad-evidence", owner_id="admin-1", call_id="call-1", scorecard_id="card-1", scorecard_version=1,
                     transcript_revision=1, result_json=json.dumps(result), sources_json="[]", status="draft"))
        db.commit()
    response = client.post("/api/v1/audits/audit-bad-evidence/review", json={"decision": "approve"})
    assert response.status_code == 422


def test_score_change_requires_and_records_reviewer_reason(audit_api):
    client, TestingSession = audit_api
    result = {"call_id": "call-1", "scorecard_id": "card-1", "scorecard_version": 1,
        "overall_score": 8, "denominator": 10, "provider": "test", "criteria": [{
            "criterion_id": "opening", "name": "Opening", "score": 8, "maximum": 10,
            "status": "assessed", "explanation": "Greeting observed", "source_ids": [],
            "evidence": [{"excerpt": "Hello, how can I help?", "segment_ids": ["seg-1"]}]}]}
    with TestingSession() as db:
        db.add(Audit(id="audit-score-change", owner_id="admin-1", call_id="call-1", scorecard_id="card-1", scorecard_version=1,
                     transcript_revision=1, result_json=json.dumps(result), sources_json="[]", status="draft"))
        db.commit()
    body = {"decision": "save_draft", "changes": [{"criterion_id": "opening", "score": 9}]}
    missing_note = client.post("/api/v1/audits/audit-score-change/review", json=body)
    assert missing_note.status_code == 422
    short_note = client.post("/api/v1/audits/audit-score-change/review", json={**body, "note": "fix"})
    assert short_note.status_code == 422
    saved = client.post("/api/v1/audits/audit-score-change/review", json={**body, "note": "Corrected after listening to the full call."})
    assert saved.status_code == 200
    with TestingSession() as db:
        event = db.query(ReviewEvent).filter_by(audit_id="audit-score-change").one()
        assert event.note == "Corrected after listening to the full call."


def test_compliance_rule_aliases_validate_regex_and_version_consistently(audit_api):
    client, TestingSession = audit_api
    invalid = client.post("/api/v1/compliance-rules", json={"name": "Disclosure", "category": "legal",
        "required_phrase": "regex:(", "severity": "high"})
    assert invalid.status_code == 422
    first = client.post("/api/v1/compliance-rules", json={"name": "Disclosure", "category": "legal",
        "required_phrase": "regex:call\\s+recorded", "severity": "high"})
    assert first.status_code == 201
    second = client.post("/api/v1/compliance-rules", json={"name": "Disclosure", "category": "legal",
        "required_phrase": "This call is recorded", "severity": "high"})
    assert second.status_code == 201
    with TestingSession() as db:
        rows = db.query(ComplianceRule).filter_by(name="Disclosure").order_by(ComplianceRule.version).all()
        assert [(row.version, row.is_active) for row in rows] == [(1, False), (2, True)]


def test_job_status_reports_queue_position(audit_api):
    client, TestingSession = audit_api
    with TestingSession() as db:
        now = datetime.now(timezone.utc)
        first = ProcessingJob(owner_id="admin-1", call_id="call-1", job_type="transcription", status="queued", stage="queued",
                              created_at=now - timedelta(minutes=2))
        second = ProcessingJob(owner_id="admin-1", call_id="call-1", job_type="transcription", status="queued", stage="queued",
                               created_at=now - timedelta(minutes=1))
        db.add_all([first, second]); db.commit()
        second_id = second.id
    response = client.get(f"/api/v1/jobs/{second_id}")
    assert response.status_code == 200
    assert response.json()["queue_position"] == 2


def test_revision_history_records_previous_version_number(audit_api):
    client, TestingSession = audit_api
    payload = {"call_id": "call-1", "source_type": "transcript", "segments": [
        {"segment_id": "seg-1", "speaker_role": "sales_rep", "text": "Updated transcript wording."}]}
    response = client.put("/api/v1/calls/call-1/transcript?note=corrected", json=payload)
    assert response.status_code == 200
    with TestingSession() as db:
        revision = db.query(TranscriptRevision).filter_by(call_id="call-1").one()
        assert revision.revision == 1


def test_stuck_job_reaper_marks_old_processing_job_retryable(audit_api, monkeypatch):
    _, TestingSession = audit_api
    monkeypatch.setattr(tasks, "SessionLocal", TestingSession)
    from app.core.config import settings
    monkeypatch.setattr(settings, "job_stale_after_minutes", 15)
    old = datetime.now(timezone.utc) - timedelta(hours=1)
    with TestingSession() as db:
        stale = ProcessingJob(owner_id="admin-1", call_id="call-1", job_type="transcription", status="processing", stage="transcribing",
                              created_at=old, updated_at=old, started_at=old)
        db.add(stale); db.commit(); stale_id = stale.id
    result = tasks.reap_stuck_jobs.run()
    assert result == {"marked_failed": 1}
    with TestingSession() as db:
        job = db.get(ProcessingJob, stale_id)
        assert job.status == "failed"
        assert job.retryable is True
        assert "Retry" in job.error_message


def test_provider_rate_limit_retry_honors_retry_after():
    from app.workers.tasks import _retry_countdown
    request = httpx.Request("POST", "https://provider.example.test")
    response = httpx.Response(429, headers={"Retry-After": "45"}, request=request)
    error = httpx.HTTPStatusError("rate limited", request=request, response=response)
    assert _retry_countdown(error, 0) == 45
