from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models import Audit, Call, ComplianceFlag, ComplianceRule, KnowledgeDocument, ProcessingJob, ReviewEvent, Scorecard, TranscriptRevision, User
from app.api.dependencies import current_user
from app.rag.store import delete_document, delete_owner
from app.services.accounts import add_starter_scorecard
from app.services.transcript_import import new_call_id, parse_transcript
from app.rag.store import index_document
from app.workers.tasks import run_audit_job
from app.services.rate_limit import consume_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])
password_hash = PasswordHash.recommended()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegistrationRequest(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=12, max_length=256)


class AccountDeletionRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class ProfileUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


def _token_for(user: User) -> TokenResponse:
    expiry = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    token = jwt.encode({"sub": user.id, "exp": expiry}, settings.secret_key, algorithm="HS256")
    return TokenResponse(access_token=token)


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(payload: RegistrationRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    consume_rate_limit("register", client_ip, settings.auth_register_limit_per_hour, 3600)
    email = str(payload.email).strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, full_name=payload.name.strip(), password_hash=password_hash.hash(payload.password))
    db.add(user)
    db.flush()
    add_starter_scorecard(db, user.id)
    db.commit()
    return _token_for(user)


@router.post("/login", response_model=TokenResponse)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> TokenResponse:
    email = form.username.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    consume_rate_limit("login", f"{client_ip}:{email}", settings.auth_login_limit_per_15_minutes, 900)
    user = db.scalar(select(User).where(User.email == email))
    if not user or not user.is_active or not password_hash.verify(form.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    return _token_for(user)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "full_name": user.full_name}


@router.patch("/me")
def update_profile(payload: ProfileUpdateRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user.full_name = payload.name.strip()
    db.commit()
    return {"id": user.id, "email": user.email, "full_name": user.full_name}


@router.post("/me/password", status_code=204)
def change_password(payload: PasswordChangeRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not password_hash.verify(payload.current_password, user.password_hash):
        raise HTTPException(401, "Current password is incorrect")
    user.password_hash = password_hash.hash(payload.new_password)
    db.commit()
    return Response(status_code=204)


@router.post("/sample-data", status_code=202)
def load_sample_data(db: Session = Depends(get_db), user: User = Depends(current_user)):
    if db.scalar(select(Call.id).where(Call.owner_id == user.id, Call.deleted_at.is_(None))) or db.scalar(
            select(KnowledgeDocument.id).where(KnowledgeDocument.owner_id == user.id)):
        raise HTTPException(409, "Sample data can only be loaded into an empty account")
    scorecard = db.scalar(select(Scorecard).where(Scorecard.owner_id == user.id, Scorecard.is_active.is_(True)))
    if not scorecard:
        scorecard = add_starter_scorecard(db, user.id)
        db.flush()
    root = Path(__file__).resolve().parents[4] / "sample_data"
    sample_transcript_path = root / "transcripts" / "sample_long_call.txt"
    call_id = new_call_id()
    transcript = parse_transcript(sample_transcript_path.name, sample_transcript_path.read_bytes())
    transcript.call_id = call_id
    upload_root = Path(settings.upload_dir)
    knowledge_root = upload_root / "knowledge"
    knowledge_root.mkdir(parents=True, exist_ok=True)
    upload_root.mkdir(parents=True, exist_ok=True)
    call_path = upload_root / f"{call_id}_sample_long_call.txt"
    call_path.write_bytes(sample_transcript_path.read_bytes())
    call = Call(id=call_id, owner_id=user.id, label="Harborlight CRM — fictional demo", source_type="transcript",
                original_filename="sample_long_call.txt", source_path=str(call_path),
                transcript_json=transcript.model_dump_json())
    db.add(call)
    docs = []
    try:
        for sample_name, category in (("sample_long_sales_playbook.txt", "sales playbook"),
                                      ("sample_long_pricing_policy.txt", "pricing policy")):
            source = root / "knowledge" / sample_name
            stored = knowledge_root / f"{user.id}_{sample_name}"
            stored.write_bytes(source.read_bytes())
            doc = KnowledgeDocument(owner_id=user.id, name=sample_name, category=category, version="demo-1",
                                    status="approved", source_path=str(stored))
            db.add(doc); db.flush(); docs.append(doc)
            index_document(doc)
        job = ProcessingJob(owner_id=user.id, call_id=call.id, job_type="audit", status="queued", stage="queued",
                            scorecard_id=scorecard.id, scorecard_version=scorecard.version, requested_by=user.id)
        db.add(job); db.commit()
    except Exception as exc:
        db.rollback()
        for doc in docs:
            try:
                delete_document(doc.id, user.id)
            except Exception:
                # Preserve the original preparation error; account-level cleanup
                # can remove any remaining vectors if Chroma recovers.
                pass
        for path in (call_path, *(Path(doc.source_path) for doc in docs)):
            path.unlink(missing_ok=True)
        raise HTTPException(503, "Sample data could not be prepared. Check that Chroma is running, then retry.") from exc
    try:
        task = run_audit_job.delay(job.id)
        job.celery_task_id = task.id
        db.commit()
    except Exception:
        job.status, job.stage, job.retryable = "failed", "failed", True
        job.error_message = "Sample audit could not be queued. Start the worker and retry the job."
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
    return {"call_id": call.id, "job_id": job.id, "document_count": len(docs), "status": job.status}


@router.delete("/me", status_code=204)
def delete_account(payload: AccountDeletionRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not password_hash.verify(payload.password, user.password_hash):
        raise HTTPException(401, "Password confirmation is incorrect")
    documents = db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.owner_id == user.id)).all()
    calls = db.scalars(select(Call).where(Call.owner_id == user.id)).all()
    audits = db.scalars(select(Audit.id).where(Audit.owner_id == user.id)).all()
    try:
        delete_owner(user.id)
    except Exception as exc:
        raise HTTPException(503, "Could not remove account knowledge vectors; try again when Chroma is available.") from exc
    for record in [*documents, *calls]:
        if record.source_path:
            Path(record.source_path).unlink(missing_ok=True)
    if audits:
        db.execute(delete(ComplianceFlag).where(ComplianceFlag.audit_id.in_(audits)))
        db.execute(delete(ReviewEvent).where(ReviewEvent.audit_id.in_(audits)))
    call_ids = [call.id for call in calls]
    if call_ids:
        db.execute(delete(TranscriptRevision).where(TranscriptRevision.call_id.in_(call_ids)))
    db.execute(delete(ProcessingJob).where(ProcessingJob.owner_id == user.id))
    db.execute(delete(Audit).where(Audit.owner_id == user.id))
    db.execute(delete(Call).where(Call.owner_id == user.id))
    db.execute(delete(KnowledgeDocument).where(KnowledgeDocument.owner_id == user.id))
    db.execute(delete(Scorecard).where(Scorecard.owner_id == user.id))
    db.execute(delete(ComplianceRule).where(ComplianceRule.owner_id == user.id))
    db.delete(user)
    db.commit()
    return Response(status_code=204)
