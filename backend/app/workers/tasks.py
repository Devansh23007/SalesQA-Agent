import logging
import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy import select

from app.database.session import SessionLocal
from app.core.config import settings
from app.models import Audit, Call, ComplianceFlag, ComplianceRule, ProcessingJob, Scorecard
from app.schemas.audit import ScorecardDefinition
from app.schemas.transcript import CanonicalTranscript
from app.services.workflow import run_audit_workflow
from app.services.transcription import transcribe_audio
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.reap_stuck_jobs")
def reap_stuck_jobs() -> dict[str, int]:
    """Mark jobs abandoned by a crashed worker as failed and user-retryable."""
    now = datetime.now(timezone.utc)
    cutoff = now.timestamp() - settings.job_stale_after_minutes * 60
    with SessionLocal() as db:
        active = db.scalars(select(ProcessingJob).where(ProcessingJob.status == "processing")).all()
        stale = []
        for job in active:
            updated = job.updated_at or job.started_at or job.created_at
            if updated and updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
            if updated and updated.timestamp() < cutoff:
                job.status, job.stage, job.retryable = "failed", "failed", True
                job.error_message = "The worker stopped updating this job. Retry it after confirming the worker is healthy."
                job.finished_at = now
                job.updated_at = now
                stale.append(job.id)
        if stale:
            db.commit()
        return {"marked_failed": len(stale)}


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError, httpx.TimeoutException, httpx.TransportError)):
        return True
    return isinstance(exc, httpx.HTTPStatusError) and (exc.response.status_code == 429 or exc.response.status_code >= 500)


def _retry_countdown(exc: Exception, retries: int) -> int:
    fallback = min(2 ** (retries + 1), 60)
    if not isinstance(exc, httpx.HTTPStatusError) or exc.response.status_code != 429:
        return fallback
    retry_after = exc.response.headers.get("Retry-After")
    if not retry_after:
        return max(10, fallback)
    try:
        seconds = float(retry_after)
    except ValueError:
        try:
            until = parsedate_to_datetime(retry_after)
            if until.tzinfo is None:
                until = until.replace(tzinfo=timezone.utc)
            seconds = (until - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return max(10, fallback)
    return max(2, min(int(seconds), 120))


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
        if not call or call.deleted_at is not None or call.owner_id != job.owner_id or not call.source_path:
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
                safe_message = str(exc) if isinstance(exc, ValueError) and str(exc) in {
                    f"Audio is longer than {max(1, settings.max_audio_duration_seconds // 60)} minutes",
                    "No speech found in this audio",
                } else ("Transcription exceeded its processing time limit. Try a shorter recording."
                        if type(exc).__name__ == "SoftTimeLimitExceeded"
                        else "Transcription failed. Check that the worker and audio services are available, then retry.")
                job.error_message = safe_message
                job.retryable = transient
                job.updated_at = datetime.now(timezone.utc)
                if transient and self.request.retries < self.max_retries:
                    job.status, job.stage = "queued", "retry_wait"
                    db.commit()
                    raise self.retry(exc=exc, countdown=_retry_countdown(exc, self.request.retries))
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
        if (not call or call.deleted_at is not None or call.owner_id != job.owner_id or not call.transcript_json or not card
                or card.owner_id != job.owner_id or card.version != job.scorecard_version):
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
            rules = db.scalars(select(ComplianceRule).where(
                ComplianceRule.owner_id == job.owner_id, ComplianceRule.is_active.is_(True))).all()
            rule_data = [{"id": rule.id, "name": rule.name, "required_phrase": rule.required_phrase,
                          "rule_type": rule.rule_type,
                          "severity": rule.severity} for rule in rules]

            def save_node(node_name: str, status: str) -> None:
                _record_node(db, job, node_name, status)

            result, feedback, sources, flag_results = run_audit_workflow(
                transcript, card.id, card.version, definition, owner_id=job.owner_id,
                on_node=save_node, rules=rule_data)
            audit = Audit(owner_id=job.owner_id, call_id=call.id, processing_job_id=job.id, scorecard_id=card.id,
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
            job.error_message = ("Audit exceeded its processing time limit. Try a shorter transcript."
                if type(exc).__name__ == "SoftTimeLimitExceeded"
                else "Audit failed. Check the configured LLM provider and worker logs, then retry if available.")
            job.retryable = transient
            job.updated_at = datetime.now(timezone.utc)
            if transient and self.request.retries < self.max_retries:
                job.status, job.stage = "queued", "retry_wait"
                db.commit()
                logger.warning("Transient audit failure for job %s; scheduling retry", job_id, exc_info=True)
                raise self.retry(exc=exc, countdown=_retry_countdown(exc, self.request.retries))
            job.status, job.stage = "failed", "failed"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            logger.exception("Audit workflow failed for job %s", job_id)
            raise
