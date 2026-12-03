import logging
import json
from datetime import datetime, timezone

import httpx
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models import Audit, Call, ComplianceFlag, ComplianceRule, ProcessingJob, Scorecard
from app.schemas.audit import ScorecardDefinition
from app.schemas.transcript import CanonicalTranscript
from app.services.workflow import run_audit_workflow
from app.services.transcription import transcribe_audio
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError, httpx.TimeoutException, httpx.TransportError)):
        return True
    return isinstance(exc, httpx.HTTPStatusError) and (exc.response.status_code == 429 or exc.response.status_code >= 500)


def _record_node(db, job: ProcessingJob, node_name: str, status: str) -> None:
    state = json.loads(job.node_status_json or "{}")
    attempt_no = str(max(job.attempt_count, 1))
    history = state.setdefault("attempts", [])
    attempt = next((item for item in history if item.get("attempt") == int(attempt_no)), None)
    if attempt is None:
        attempt = {"attempt": int(attempt_no), "nodes": {}}
        history.append(attempt)
    attempt["nodes"][node_name] = status
    state["current_attempt"] = int(attempt_no)
    state["nodes"] = attempt["nodes"]
    job.node_status_json = json.dumps(state)
    job.stage = node_name
    job.updated_at = datetime.now(timezone.utc)
    db.commit()


@celery_app.task(bind=True, max_retries=2)
def transcribe_call(self, job_id: str) -> dict[str, str]:
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if not job or not job.call_id:
            raise ValueError("Processing job or call not found")
        if job.status == "completed":
            return {"job_id": job_id, "status": job.status}
        call = db.get(Call, job.call_id)
        if not call or not call.source_path:
            job.status, job.stage, job.retryable = "failed", "failed", False
            job.error_message = "Audio source file is unavailable."
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            return {"job_id": job_id, "status": job.status}
        job.status, job.stage = "processing", "transcribing"
        job.attempt_count += 1
        job.started_at = job.started_at or datetime.now(timezone.utc)
        job.finished_at, job.retryable = None, False
        job.updated_at = datetime.now(timezone.utc)
        db.commit()
        try:
            transcript = transcribe_audio(call.source_path, call.id)
            call.transcript_json = transcript.model_dump_json()
            job.status, job.stage = "completed", "awaiting_review"
            job.retryable = False
            job.finished_at = datetime.now(timezone.utc)
            job.updated_at = job.finished_at
            db.commit()
            return {"job_id": job_id, "status": job.status}
        except Exception as exc:
            db.rollback()
            job = db.get(ProcessingJob, job_id)
            if job:
                transient = _is_transient(exc)
                job.error_message = f"Transcription failed ({type(exc).__name__}); check worker logs."
                job.retryable = transient
                job.updated_at = datetime.now(timezone.utc)
                if transient and self.request.retries < self.max_retries:
                    job.status, job.stage = "queued", "retry_wait"
                    db.commit()
                    raise self.retry(exc=exc, countdown=2 ** (self.request.retries + 1))
                job.status, job.stage = "failed", "failed"
                job.finished_at = datetime.now(timezone.utc)
                db.commit()
            logger.exception("Audio transcription failed for job %s", job_id)
            raise


@celery_app.task(bind=True, max_retries=2)
def run_audit_job(self, job_id: str) -> dict[str, str]:
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if not job or job.job_type != "audit" or not job.call_id:
            raise ValueError("Audit job not found")
        previous = db.scalar(select(Audit).where(Audit.processing_job_id == job.id))
        if previous:
            job.status, job.stage, job.retryable = "completed", "awaiting_review", False
            job.finished_at = job.finished_at or datetime.now(timezone.utc)
            db.commit()
            return {"job_id": job.id, "audit_id": previous.id, "status": "completed"}
        if job.status == "completed":
            return {"job_id": job.id, "status": "completed"}
        if job.status == "processing":
            return {"job_id": job.id, "status": "processing"}
        call = db.get(Call, job.call_id)
        card = db.get(Scorecard, job.scorecard_id) if job.scorecard_id else None
        if not call or not call.transcript_json or not card or card.version != job.scorecard_version:
            job.status, job.stage, job.retryable = "failed", "failed", False
            job.error_message = "Audit inputs are unavailable or changed; create a new audit request."
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            return {"job_id": job.id, "status": "failed"}
        job.status, job.stage = "processing", "normalizing"
        job.attempt_count += 1
        job.started_at = job.started_at or datetime.now(timezone.utc)
        job.finished_at, job.retryable = None, False
        job.updated_at = datetime.now(timezone.utc)
        node_state = json.loads(job.node_status_json or "{}")
        node_state["current_attempt"] = job.attempt_count
        node_state["nodes"] = {}
        node_state.setdefault("attempts", []).append({"attempt": job.attempt_count, "nodes": {}})
        job.node_status_json = json.dumps(node_state)
        db.commit()

        try:
            transcript = CanonicalTranscript.model_validate_json(call.transcript_json)
            definition = ScorecardDefinition.model_validate_json(card.definition_json)
            rules = db.scalars(select(ComplianceRule).where(ComplianceRule.is_active.is_(True))).all()
            rule_data = [{"id": rule.id, "name": rule.name, "required_phrase": rule.required_phrase,
                          "severity": rule.severity} for rule in rules]

            def save_node(node_name: str, status: str) -> None:
                _record_node(db, job, node_name, status)

            result, feedback, sources, flag_results = run_audit_workflow(
                transcript, card.id, card.version, definition, on_node=save_node, rules=rule_data)
            audit = Audit(call_id=call.id, processing_job_id=job.id, scorecard_id=card.id,
                          scorecard_version=card.version, transcript_revision=call.transcript_revision,
                          result_json=result.model_dump_json(),
                          sources_json=json.dumps(sources), overall_score=result.overall_score,
                          denominator=result.denominator, status="draft", feedback_json=json.dumps(feedback))
            db.add(audit)
            db.flush()
            db.add_all([ComplianceFlag(audit_id=audit.id, rule_id=flag["rule_id"], severity=flag["severity"],
                                       status=flag["status"], evidence_json=json.dumps(flag["evidence"]))
                        for flag in flag_results])
            job.status, job.stage, job.retryable = "completed", "awaiting_review", False
            job.error_message = None
            job.finished_at = datetime.now(timezone.utc)
            job.updated_at = job.finished_at
            db.commit()
            return {"job_id": job.id, "audit_id": audit.id, "status": "completed"}
        except Exception as exc:
            db.rollback()
            job = db.get(ProcessingJob, job_id)
            # Celery can redeliver after a successful commit but before message
            # acknowledgement. The unique job link is the final idempotency guard.
            existing = db.scalar(select(Audit).where(Audit.processing_job_id == job_id))
            if existing:
                job.status, job.stage, job.retryable = "completed", "awaiting_review", False
                job.error_message = None
                job.finished_at = job.finished_at or datetime.now(timezone.utc)
                db.commit()
                return {"job_id": job_id, "audit_id": existing.id, "status": "completed"}
            transient = _is_transient(exc)
            job.error_message = f"Audit failed ({type(exc).__name__}); check provider configuration and server logs."
            job.retryable = transient
            job.updated_at = datetime.now(timezone.utc)
            if transient and self.request.retries < self.max_retries:
                job.status, job.stage = "queued", "retry_wait"
                db.commit()
                logger.warning("Transient audit failure for job %s; scheduling retry", job_id, exc_info=True)
                raise self.retry(exc=exc, countdown=2 ** (self.request.retries + 1))
            job.status, job.stage = "failed", "failed"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            logger.exception("Audit workflow failed for job %s", job_id)
            raise
