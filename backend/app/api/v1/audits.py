import json
import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Response
import math
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import current_user, require_roles
from app.database.session import get_db
from app.models import Audit, Call, ComplianceFlag, ComplianceRule, ProcessingJob, ReviewEvent, Scorecard, User, UserRole
from app.schemas.audit import ScorecardDefinition
from app.schemas.review import ReviewRequest
from app.services.access import accessible_call, accessible_audit
from app.core.config import settings
from app.services.scoring import calculate_overall
from app.workers.tasks import run_audit_job

router = APIRouter(tags=["audits"])


@router.post("/scorecards", status_code=201)
def create_scorecard(definition: ScorecardDefinition, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    if len({c.id for c in definition.criteria}) != len(definition.criteria):
        raise HTTPException(422, "Criterion IDs must be unique")
    if not math.isclose(sum(c.maximum for c in definition.criteria), definition.total_points):
        raise HTTPException(422, "Criterion maxima must sum to total_points")
    previous = db.scalar(select(Scorecard).where(Scorecard.name == definition.name).order_by(Scorecard.version.desc()))
    card = Scorecard(name=definition.name, version=(previous.version + 1 if previous else 1), definition_json=definition.model_dump_json())
    db.add(card)
    db.commit()
    return {"scorecard_id": card.id, "name": card.name, "version": card.version}


@router.get("/scorecards")
def list_scorecards(db: Session = Depends(get_db), user: User = Depends(current_user)):
    cards = db.scalars(select(Scorecard).where(Scorecard.is_active.is_(True)).order_by(Scorecard.name, Scorecard.version.desc())).all()
    return [{"scorecard_id": c.id, "name": c.name, "version": c.version, "definition": json.loads(c.definition_json)} for c in cards]


@router.post("/calls/{call_id}/audit", status_code=202)
def audit_call(call_id: str, scorecard_id: str, response: Response,
               idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
               db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst))):
    call = accessible_call(db, call_id, user)
    card = db.get(Scorecard, scorecard_id)
    if not call or not call.transcript_json:
        raise HTTPException(404, "Call transcript not found")
    if not card or not card.is_active:
        raise HTTPException(404, "Active scorecard not found")
    if sum(len(segment.get("text", "")) for segment in json.loads(call.transcript_json).get("segments", [])) > settings.max_audit_transcript_chars:
        raise HTTPException(413, "Transcript exceeds the configured audit context limit")
    transcript_fingerprint = hashlib.sha256(call.transcript_json.encode()).hexdigest()
    default_key = hashlib.sha256(f"audit:{call.id}:{card.id}:{card.version}:{transcript_fingerprint}".encode()).hexdigest()
    request_key = idempotency_key or default_key
    fingerprint = hashlib.sha256(f"{call.id}:{card.id}:{card.version}:{transcript_fingerprint}".encode()).hexdigest()
    existing_job = db.scalar(select(ProcessingJob).where(
        ProcessingJob.call_id == call.id, ProcessingJob.job_type == "audit",
        ProcessingJob.idempotency_key == request_key))
    if existing_job:
        if existing_job.request_fingerprint != fingerprint:
            raise HTTPException(409, "Idempotency-Key was already used for a different audit request")
        response.status_code = 200
        existing_audit = db.scalar(select(Audit).where(Audit.processing_job_id == existing_job.id))
        return {"job_id": existing_job.id, "status": existing_job.status, "stage": existing_job.stage,
                "attempt_count": existing_job.attempt_count, "retryable": existing_job.retryable,
                "error": existing_job.error_message, "audit_id": existing_audit.id if existing_audit else None}
    job = ProcessingJob(call_id=call.id, job_type="audit", status="queued", stage="queued",
                        node_status_json="{}", idempotency_key=request_key,
                        request_fingerprint=fingerprint, scorecard_id=card.id,
                        scorecard_version=card.version, requested_by=user.id)
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_job = db.scalar(select(ProcessingJob).where(
            ProcessingJob.call_id == call.id, ProcessingJob.job_type == "audit",
            ProcessingJob.idempotency_key == request_key))
        if not existing_job or existing_job.request_fingerprint != fingerprint:
            raise HTTPException(409, "Audit request could not be deduplicated")
        response.status_code = 200
        existing_audit = db.scalar(select(Audit).where(Audit.processing_job_id == existing_job.id))
        return {"job_id": existing_job.id, "status": existing_job.status, "stage": existing_job.stage,
                "attempt_count": existing_job.attempt_count, "retryable": existing_job.retryable,
                "error": existing_job.error_message, "audit_id": existing_audit.id if existing_audit else None}
    try:
        task = run_audit_job.delay(job.id)
        job.celery_task_id = task.id
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.get(ProcessingJob, job.id)
        job.status, job.stage, job.retryable = "failed", "failed", True
        job.error_message = "Audit job could not be queued. Retry it after confirming the worker is running."
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(503, job.error_message) from exc
    return {"job_id": job.id, "status": job.status, "stage": job.stage,
            "attempt_count": job.attempt_count, "retryable": job.retryable, "audit_id": None}


@router.get("/audits/{audit_id}")
def get_audit(audit_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    audit = accessible_audit(db, audit_id, user)
    return {"audit_id": audit.id, "call_id": audit.call_id, "status": audit.status,
            "result": json.loads(audit.reviewed_result_json or audit.result_json),
            "ai_result": json.loads(audit.result_json), "sources": json.loads(audit.sources_json),
            "feedback": json.loads(audit.feedback_json or "{}"), "reviewed_score": audit.reviewed_overall_score}


@router.post("/audits/{audit_id}/review")
def review_audit(audit_id: str, request: ReviewRequest, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst))):
    audit = accessible_audit(db, audit_id, user)
    raw_result = json.loads(audit.result_json)
    reviewed = json.loads(audit.reviewed_result_json or audit.result_json)
    card = db.get(Scorecard, audit.scorecard_id)
    call = accessible_call(db, audit.call_id, user)
    if request.decision == "approve" and audit.transcript_revision != call.transcript_revision:
        raise HTTPException(409, "The transcript changed after this audit. Run a new audit before approving it.")
    definition = ScorecardDefinition.model_validate_json(card.definition_json)
    definitions = {c.id: c for c in definition.criteria}
    changes = []
    for change in request.changes:
        row = next((c for c in reviewed["criteria"] if c["criterion_id"] == change.criterion_id), None)
        criterion = definitions.get(change.criterion_id)
        if not row or not criterion:
            raise HTTPException(422, f"Unknown criterion: {change.criterion_id}")
        if change.score is not None and not 0 <= change.score <= criterion.maximum:
            raise HTTPException(422, f"Score must be between 0 and {criterion.maximum}")
        if change.score is not None and not row.get("evidence"):
            raise HTTPException(422, f"Cannot assess {change.criterion_id} without transcript evidence")
        before = dict(row)
        row["score"] = change.score
        row["status"] = "assessed" if change.score is not None else "insufficient_evidence"
        if change.explanation:
            row["explanation"] = change.explanation
        changes.append({"criterion_id": change.criterion_id, "before": before, "after": dict(row)})
    from app.schemas.audit import AuditResult
    validated = calculate_overall(AuditResult.model_validate(reviewed))
    audit.reviewed_result_json = validated.model_dump_json()
    audit.reviewed_overall_score = validated.overall_score
    audit.status = {"approve": "approved", "reject": "rejected", "save_draft": "draft"}[request.decision]
    if request.decision in {"approve", "reject"}:
        audit.reviewed_by, audit.reviewed_at = user.id, datetime.now(timezone.utc)
    event = ReviewEvent(audit_id=audit.id, reviewer_id=user.id, event_type=request.decision,
                        changes_json=json.dumps(changes), note=request.note)
    db.add(event)
    db.flush()
    db.commit()
    return {"audit_id": audit.id, "status": audit.status, "reviewed_result": validated, "review_event_id": event.id}


@router.post("/compliance/rules", status_code=201)
def create_compliance_rule(name: str, category: str, required_phrase: str, severity: str = "medium",
                           db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    if severity not in {"low", "medium", "high", "critical"}:
        raise HTTPException(422, "Invalid severity")
    previous = db.scalar(select(ComplianceRule).where(ComplianceRule.name == name).order_by(ComplianceRule.version.desc()))
    rule = ComplianceRule(name=name, version=(previous.version + 1 if previous else 1), category=category,
                          required_phrase=required_phrase, severity=severity)
    if previous:
        previous.is_active = False
    db.add(rule)
    db.commit()
    return {"rule_id": rule.id, "version": rule.version}


@router.get("/audits/{audit_id}/flags")
def list_flags(audit_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    accessible_audit(db, audit_id, user)
    rows = db.scalars(select(ComplianceFlag).where(ComplianceFlag.audit_id == audit_id)).all()
    return [{"flag_id": r.id, "rule_id": r.rule_id, "severity": r.severity, "status": r.status,
             "evidence": json.loads(r.evidence_json), "reviewer_note": r.reviewer_note} for r in rows]


@router.patch("/compliance/flags/{flag_id}")
def review_flag(flag_id: str, decision: str, note: str, db: Session = Depends(get_db),
                user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst))):
    flag = db.get(ComplianceFlag, flag_id)
    if not flag:
        raise HTTPException(404, "Compliance flag not found")
    accessible_audit(db, flag.audit_id, user)
    if decision not in {"confirmed", "dismissed"}:
        raise HTTPException(422, "Decision must be confirmed or dismissed")
    flag.status, flag.reviewer_note = decision, note
    db.add(ReviewEvent(audit_id=flag.audit_id, reviewer_id=user.id, event_type=f"flag_{decision}",
                       changes_json=json.dumps({"flag_id": flag.id}), note=note))
    db.commit()
    return {"flag_id": flag.id, "status": flag.status}
