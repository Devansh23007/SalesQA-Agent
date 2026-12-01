import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
import math
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user, require_roles
from app.database.session import get_db
from app.models import Audit, Call, ComplianceFlag, ComplianceRule, ProcessingJob, ReviewEvent, Scorecard, User, UserRole
from app.schemas.audit import ScorecardDefinition
from app.schemas.review import ReviewRequest
from app.schemas.transcript import CanonicalTranscript
from app.services.scoring import calculate_overall
from app.services.workflow import run_audit_workflow
from app.services.access import accessible_call, accessible_audit
from app.core.config import settings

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


@router.post("/calls/{call_id}/audit", status_code=201)
def audit_call(call_id: str, scorecard_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst))):
    call = accessible_call(db, call_id, user)
    card = db.get(Scorecard, scorecard_id)
    if not call or not call.transcript_json:
        raise HTTPException(404, "Call transcript not found")
    if not card or not card.is_active:
        raise HTTPException(404, "Active scorecard not found")
    existing = db.scalar(select(Audit).where(Audit.call_id == call_id, Audit.scorecard_id == card.id,
        Audit.scorecard_version == card.version, Audit.status == "draft").order_by(Audit.created_at.desc()))
    if existing:
        return {"audit_id": existing.id, "status": existing.status, "result": json.loads(existing.result_json),
                "feedback": json.loads(existing.feedback_json or "{}"), "sources": json.loads(existing.sources_json or "[]")}
    transcript = CanonicalTranscript.model_validate_json(call.transcript_json)
    if sum(len(segment.text) for segment in transcript.segments) > settings.max_audit_transcript_chars:
        raise HTTPException(413, "Transcript exceeds the configured audit context limit")
    definition = ScorecardDefinition.model_validate_json(card.definition_json)
    job = ProcessingJob(call_id=call.id, job_type="audit", status="processing", stage="normalizing", node_status_json="{}")
    db.add(job)
    db.commit()
    node_status = {}
    def save_node(node_name: str):
        node_status[node_name] = "completed"
        job.stage, job.node_status_json = node_name, json.dumps(node_status)
        db.commit()
    try:
        rules = db.scalars(select(ComplianceRule).where(ComplianceRule.is_active.is_(True))).all()
        rule_data = [{"id": r.id, "name": r.name, "required_phrase": r.required_phrase, "severity": r.severity} for r in rules]
        result, feedback, sources, flag_results = run_audit_workflow(
            transcript, card.id, card.version, definition, on_node=save_node, rules=rule_data)
    except Exception as exc:
        db.rollback()
        job = db.get(ProcessingJob, job.id)
        job.status, job.stage = "failed", "failed"
        job.error_message = "Audit workflow failed; check provider configuration and server logs."
        db.commit()
        raise HTTPException(502, "Audit workflow failed. Check provider configuration and server logs.") from exc
    audit = Audit(call_id=call_id, scorecard_id=card.id, scorecard_version=card.version,
                  result_json=result.model_dump_json(), sources_json=json.dumps(sources), overall_score=result.overall_score,
                  denominator=result.denominator, status="draft", feedback_json=json.dumps(feedback))
    db.add(audit)
    db.flush()
    db.add_all([ComplianceFlag(audit_id=audit.id, rule_id=flag["rule_id"], severity=flag["severity"],
        status=flag["status"], evidence_json=json.dumps(flag["evidence"])) for flag in flag_results])
    job.status, job.stage = "completed", "awaiting_review"
    db.commit()
    return {"audit_id": audit.id, "job_id": job.id, "status": audit.status, "result": result, "feedback": feedback, "sources": sources}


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
