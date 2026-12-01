import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user, require_roles
from app.core.config import settings
from app.database.session import get_db
from app.models import Call, ProcessingJob, User, UserRole
from app.schemas.transcript import CanonicalTranscript, TranscriptImportResponse
from app.services.transcript_import import new_call_id, parse_transcript, read_upload
from app.services.access import accessible_call

router = APIRouter(prefix="/calls", tags=["calls"])


@router.post("/transcripts", response_model=TranscriptImportResponse, status_code=201)
async def import_transcript(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst))):
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await read_upload(file, max_bytes)
    filename = file.filename or "transcript"
    transcript = parse_transcript(filename, content)
    call_id = new_call_id()
    transcript.call_id = call_id
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    source_path = upload_dir / f"{call_id}_{safe_name}"
    source_path.write_bytes(content)
    call = Call(id=call_id, source_type="transcript", original_filename=safe_name,
                source_path=str(source_path), transcript_json=transcript.model_dump_json())
    db.add(call)
    db.commit()
    return TranscriptImportResponse(call_id=call_id, transcript=transcript)


@router.get("")
def list_calls(skip: int = 0, limit: int = 50, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if skip < 0 or not 1 <= limit <= 100:
        raise HTTPException(422, "skip must be nonnegative and limit must be between 1 and 100")
    latest_status = select(ProcessingJob.status).where(ProcessingJob.call_id == Call.id).order_by(ProcessingJob.created_at.desc()).limit(1).scalar_subquery()
    query = select(Call, latest_status).order_by(Call.created_at.desc())
    if user.role.value == "sales_manager":
        from app.models import Representative
        if not user.team_id:
            return []
        query = query.join(Representative, Call.representative_id == Representative.id).where(Representative.team_id == user.team_id)
    rows = db.execute(query.offset(skip).limit(limit)).all()
    return [{"id": call.id, "source_type": call.source_type, "created_at": call.created_at,
             "processing_status": status} for call, status in rows]


@router.get("/{call_id}")
def get_call(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = accessible_call(db, call_id, user)
    job = db.scalar(select(ProcessingJob).where(ProcessingJob.call_id == call.id).order_by(ProcessingJob.created_at.desc()))
    return {"id": call.id, "source_type": call.source_type, "created_at": call.created_at,
            "processing_status": {"job_id": job.id, "job_type": job.job_type, "status": job.status, "stage": job.stage, "error": job.error_message} if job else None,
            "transcript": CanonicalTranscript.model_validate_json(call.transcript_json) if call.transcript_json else None}


@router.get("/{call_id}/audits")
def get_call_audits(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from app.models import Audit
    accessible_call(db, call_id, user)
    rows = db.scalars(select(Audit).where(Audit.call_id == call_id).order_by(Audit.created_at.desc())).all()
    return [{"audit_id": row.id, "status": row.status, "result": json.loads(row.reviewed_result_json or row.result_json),
             "ai_result": json.loads(row.result_json), "feedback": json.loads(row.feedback_json or "{}"),
             "sources": json.loads(row.sources_json or "[]"),
             "reviewed_score": row.reviewed_overall_score} for row in rows]
