import json
from datetime import date, datetime, time, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.dependencies import current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import Audit, Call, ComplianceFlag, ProcessingJob, ReviewEvent, TranscriptRevision, User
from app.schemas.transcript import CanonicalTranscript, TranscriptImportResponse
from app.services.transcript_import import new_call_id, parse_transcript, read_upload
from app.services.access import accessible_call

router = APIRouter(prefix="/calls", tags=["calls"])


@router.post("/transcripts", response_model=TranscriptImportResponse, status_code=201)
async def import_transcript(file: UploadFile = File(...), label: str | None = Form(None),
                           db: Session = Depends(get_db), user: User = Depends(current_user)):
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await read_upload(file, max_bytes)
    filename = file.filename or "transcript"
    transcript = parse_transcript(filename, content)
    if sum(len(segment.text) for segment in transcript.segments) > settings.max_transcript_chars:
        raise HTTPException(429, f"Transcript exceeds the per-account limit of {settings.max_transcript_chars} characters.")
    call_id = new_call_id()
    transcript.call_id = call_id
    if label is not None and len(label) > 120:
        raise HTTPException(422, "Label must be 120 characters or fewer")
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    source_path = upload_dir / f"{call_id}_{safe_name}"
    source_path.write_bytes(content)
    call = Call(id=call_id, owner_id=user.id, label=label.strip() if label and label.strip() else None,
                source_type="transcript", original_filename=safe_name,
                source_path=str(source_path), transcript_json=transcript.model_dump_json())
    db.add(call)
    db.commit()
    return TranscriptImportResponse(call_id=call_id, transcript=transcript)


@router.get("")
def list_calls(skip: int = 0, limit: int = 50, label: str | None = None,
               source_type: str | None = None, start_date: date | None = None, end_date: date | None = None,
               db: Session = Depends(get_db), user: User = Depends(current_user)):
    if skip < 0 or not 1 <= limit <= 100:
        raise HTTPException(422, "skip must be nonnegative and limit must be between 1 and 100")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(422, "start_date must be on or before end_date")
    latest_status = select(ProcessingJob.status).where(ProcessingJob.call_id == Call.id,
        ProcessingJob.owner_id == user.id).order_by(ProcessingJob.created_at.desc()).limit(1).scalar_subquery()
    query = select(Call, latest_status).where(Call.owner_id == user.id, Call.deleted_at.is_(None)).order_by(Call.created_at.desc())
    if label:
        query = query.where(Call.label == label)
    if source_type:
        if source_type not in {"audio", "transcript"}:
            raise HTTPException(422, "source_type must be audio or transcript")
        query = query.where(Call.source_type == source_type)
    if start_date:
        query = query.where(Call.created_at >= datetime.combine(start_date, time.min, timezone.utc))
    if end_date:
        query = query.where(Call.created_at <= datetime.combine(end_date, time.max, timezone.utc))
    rows = db.execute(query.offset(skip).limit(limit)).all()
    return [{"id": call.id, "source_type": call.source_type, "label": call.label, "created_at": call.created_at,
             "processing_status": status} for call, status in rows]


@router.get("/{call_id}")
def get_call(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = accessible_call(db, call_id, user)
    job = db.scalar(select(ProcessingJob).where(ProcessingJob.call_id == call.id,
        ProcessingJob.owner_id == user.id).order_by(ProcessingJob.created_at.desc()))
    return {"id": call.id, "source_type": call.source_type, "created_at": call.created_at,
            "transcript_revision": call.transcript_revision,
            "processing_status": {"job_id": job.id, "job_type": job.job_type, "status": job.status,
                                  "stage": job.stage, "error": job.error_message,
                                  "attempt_count": job.attempt_count, "retryable": job.retryable,
                                  "nodes": json.loads(job.node_status_json or "{}")}
            if job else None,
            "transcript": CanonicalTranscript.model_validate_json(call.transcript_json) if call.transcript_json else None}


@router.put("/{call_id}/transcript")
def correct_transcript(call_id: str, transcript: CanonicalTranscript, note: str = Query(min_length=1, max_length=500),
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = accessible_call(db, call_id, user)
    if not call.transcript_json:
        raise HTTPException(409, "A transcript must exist before it can be corrected")
    if not note.strip():
        raise HTTPException(422, "A correction note is required")
    previous = CanonicalTranscript.model_validate_json(call.transcript_json)
    if transcript.call_id not in (None, call.id):
        raise HTTPException(422, "Transcript call_id does not match the requested call")
    if transcript.source_type != previous.source_type:
        raise HTTPException(422, "Transcript source type cannot be changed")
    previous_revision = call.transcript_revision
    transcript.call_id = call.id
    db.add(TranscriptRevision(call_id=call.id, revision=previous_revision,
                              transcript_json=previous.model_dump_json(), changed_by=user.id, note=note.strip()))
    db.execute(update(Audit).where(Audit.call_id == call.id, Audit.owner_id == user.id,
                                   Audit.status == "approved").values(status="stale"))
    call.transcript_revision = previous_revision + 1
    call.transcript_json = transcript.model_dump_json()
    db.commit()
    return {"call_id": call.id, "transcript_revision": call.transcript_revision,
            "transcript": transcript, "audits_require_reprocessing": bool(db.scalar(select(Audit.id).where(
                Audit.call_id == call.id, Audit.owner_id == user.id)))}


@router.get("/{call_id}/transcript/revisions")
def list_transcript_revisions(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = accessible_call(db, call_id, user)
    rows = db.scalars(select(TranscriptRevision).where(TranscriptRevision.call_id == call.id)
                      .order_by(TranscriptRevision.revision.desc())).all()
    return [{"revision": row.revision, "changed_by": row.changed_by, "note": row.note,
             "created_at": row.created_at, "transcript": json.loads(row.transcript_json)} for row in rows]


@router.get("/{call_id}/audits")
def get_call_audits(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from app.models import Audit
    accessible_call(db, call_id, user)
    rows = db.scalars(select(Audit).where(Audit.call_id == call_id, Audit.owner_id == user.id).order_by(Audit.created_at.desc())).all()
    current_call = db.get(Call, call_id)
    return [{"audit_id": row.id, "job_id": row.processing_job_id, "status": row.status,
             "transcript_revision": row.transcript_revision,
             "outdated": row.transcript_revision != current_call.transcript_revision,
             "result": json.loads(row.reviewed_result_json or row.result_json),
             "ai_result": json.loads(row.result_json), "feedback": json.loads(row.feedback_json or "{}"),
             "sources": json.loads(row.sources_json or "[]"),
             "reviewed_score": row.reviewed_overall_score} for row in rows]


@router.delete("/{call_id}", status_code=204)
def delete_call(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = accessible_call(db, call_id, user)
    call.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=204)
