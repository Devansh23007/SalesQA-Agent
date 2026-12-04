from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pathlib import Path
import json
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import Audit, Call, ProcessingJob, Scorecard, User
from app.services.transcript_import import new_call_id, read_upload
from app.workers.tasks import run_audit_job, transcribe_call
from fastapi.responses import FileResponse

router = APIRouter(tags=["jobs"])
ALLOWED_AUDIO = {".wav", ".mp3", ".m4a"}


@router.post("/calls/audio", status_code=202)
async def upload_audio(file: UploadFile = File(...), label: str | None = Form(None),
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_AUDIO:
        raise HTTPException(415, "Supported audio formats are WAV, MP3, and M4A")
    content = await read_upload(file, settings.max_upload_size_mb * 1024 * 1024)
    has_mp3_frame = len(content) > 1 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0
    if not (content.startswith(b"RIFF") or content.startswith(b"ID3") or content[4:8] == b"ftyp" or has_mp3_frame):
        raise HTTPException(415, "File content does not match a supported audio format")
    if label is not None and len(label) > 120:
        raise HTTPException(422, "Label must be 120 characters or fewer")
    call_id = new_call_id()
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{call_id}_{filename}"
    path.write_bytes(content)
    call = Call(id=call_id, owner_id=user.id, label=label.strip() if label and label.strip() else None,
                source_type="audio", original_filename=filename, source_path=str(path))
    job = ProcessingJob(owner_id=user.id, call_id=call_id, status="queued", stage="uploaded")
    db.add_all([call, job])
    db.commit()
    try:
        task = transcribe_call.delay(job.id)
        job.celery_task_id = task.id
        db.commit()
    except Exception as exc:
        job.status, job.stage, job.retryable = "failed", "failed", True
        job.error_message = "Unable to enqueue transcription job; confirm that the worker is running."
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(503, "Audio saved but transcription queue is unavailable") from exc
    return {"call_id": call_id, "job_id": job.id, "status": job.status}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id, ProcessingJob.owner_id == user.id))
    if not job:
        raise HTTPException(404, "Processing job not found")
    if job.call_id:
        from app.services.access import accessible_call
        accessible_call(db, job.call_id, user)
    queue_position = None
    if job.status == "queued":
        ahead = db.scalar(select(func.count(ProcessingJob.id)).where(
            ProcessingJob.owner_id == user.id, ProcessingJob.status == "queued",
            ProcessingJob.created_at < job.created_at)) or 0
        queue_position = int(ahead) + 1
    return {"job_id": job.id, "call_id": job.call_id, "status": job.status,
            "job_type": job.job_type, "stage": job.stage, "nodes": json.loads(job.node_status_json or "{}"),
            "error": job.error_message, "attempt_count": job.attempt_count, "retryable": job.retryable,
            "queue_position": queue_position,
            "started_at": job.started_at, "finished_at": job.finished_at, "updated_at": job.updated_at,
            "audit_id": db.scalar(select(Audit.id).where(Audit.owner_id == user.id, Audit.processing_job_id == job.id))
            if job.job_type == "audit" else None}


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    job = db.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id, ProcessingJob.owner_id == user.id))
    if not job or not job.call_id:
        raise HTTPException(404, "Processing job not found")
    stale_cutoff = datetime.now(timezone.utc).timestamp() - settings.job_stale_after_minutes * 60
    updated_at = job.updated_at or job.created_at
    if updated_at and updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    stale = job.status in {"queued", "processing", "retry_wait"} and updated_at and updated_at.timestamp() < stale_cutoff
    if job.status != "failed" and not stale:
        raise HTTPException(409, f"Only failed jobs or jobs inactive for {settings.job_stale_after_minutes} minutes can be retried")
    call = db.get(Call, job.call_id)
    if not call or call.deleted_at is not None or call.owner_id != user.id:
        raise HTTPException(404, "Call not found")
    if job.job_type == "transcription":
        if not call.source_path or not Path(call.source_path).is_file():
            raise HTTPException(404, "Original audio file is unavailable")
        task_fn, job.stage = transcribe_call, "uploaded"
    elif job.job_type == "audit":
        card = db.scalar(select(Scorecard).where(Scorecard.id == job.scorecard_id, Scorecard.owner_id == user.id)) if job.scorecard_id else None
        if not call.transcript_json or not card or not job.scorecard_version:
            raise HTTPException(409, "Audit inputs are unavailable; create a new audit request")
        task_fn, job.stage = run_audit_job, "queued"
    else:
        raise HTTPException(409, "This job type cannot be retried")
    job.status, job.error_message, job.retryable = "queued", None, False
    job.finished_at = None
    job.updated_at = datetime.now(timezone.utc)
    db.commit()
    try:
        task = task_fn.delay(job.id)
        job.celery_task_id = task.id
        db.commit()
    except Exception as exc:
        job.status, job.stage, job.retryable = "failed", "failed", True
        job.error_message = "Unable to enqueue job; check that the worker is running."
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(503, job.error_message) from exc
    return {"job_id": job.id, "status": job.status, "job_type": job.job_type}


@router.get("/calls/{call_id}/audio")
def get_audio(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from app.services.access import accessible_call
    call = accessible_call(db, call_id, user)
    if call.source_type != "audio" or not call.source_path or not Path(call.source_path).is_file():
        raise HTTPException(404, "Audio file not available")
    media_type = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}.get(Path(call.source_path).suffix.lower(), "application/octet-stream")
    return FileResponse(call.source_path, media_type=media_type, filename=call.original_filename or "call-audio")
