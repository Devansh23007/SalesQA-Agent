from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pathlib import Path
import json
from sqlalchemy.orm import Session

from app.api.dependencies import current_user, require_roles
from app.core.config import settings
from app.database.session import get_db
from app.models import Call, ProcessingJob, User, UserRole
from app.services.transcript_import import new_call_id, read_upload
from app.workers.tasks import transcribe_call
from fastapi.responses import FileResponse

router = APIRouter(tags=["jobs"])
ALLOWED_AUDIO = {".wav", ".mp3", ".m4a"}


@router.post("/calls/audio", status_code=202)
async def upload_audio(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst))):
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_AUDIO:
        raise HTTPException(415, "Supported audio formats are WAV, MP3, and M4A")
    content = await read_upload(file, settings.max_upload_size_mb * 1024 * 1024)
    has_mp3_frame = len(content) > 1 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0
    if not (content.startswith(b"RIFF") or content.startswith(b"ID3") or content[4:8] == b"ftyp" or has_mp3_frame):
        raise HTTPException(415, "File content does not match a supported audio format")
    call_id = new_call_id()
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{call_id}_{filename}"
    path.write_bytes(content)
    call = Call(id=call_id, source_type="audio", original_filename=filename, source_path=str(path))
    job = ProcessingJob(call_id=call_id, status="queued", stage="uploaded")
    db.add_all([call, job])
    db.commit()
    try:
        transcribe_call.delay(job.id)
    except Exception as exc:
        job.status, job.stage, job.error_message = "failed", "queued", "Unable to enqueue transcription job"
        db.commit()
        raise HTTPException(503, "Audio saved but transcription queue is unavailable") from exc
    return {"call_id": call_id, "job_id": job.id, "status": job.status}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(404, "Processing job not found")
    if job.call_id:
        from app.services.access import accessible_call
        accessible_call(db, job.call_id, user)
    return {"job_id": job.id, "call_id": job.call_id, "status": job.status,
            "job_type": job.job_type, "stage": job.stage, "nodes": json.loads(job.node_status_json or "{}"), "error": job.error_message}


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst))):
    job = db.get(ProcessingJob, job_id)
    if not job or not job.call_id:
        raise HTTPException(404, "Processing job not found")
    if job.job_type != "transcription" or job.status != "failed":
        raise HTTPException(409, "Only failed transcription jobs can be retried")
    call = db.get(Call, job.call_id)
    if not call or not call.source_path or not Path(call.source_path).is_file():
        raise HTTPException(404, "Original audio file is unavailable")
    job.status, job.stage, job.error_message = "queued", "uploaded", None
    db.commit()
    try:
        transcribe_call.delay(job.id)
    except Exception as exc:
        job.status, job.error_message = "failed", "Unable to enqueue transcription job"
        db.commit()
        raise HTTPException(503, "Transcription queue is unavailable") from exc
    return {"job_id": job.id, "status": job.status}


@router.get("/calls/{call_id}/audio")
def get_audio(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from app.services.access import accessible_call
    call = accessible_call(db, call_id, user)
    if call.source_type != "audio" or not call.source_path or not Path(call.source_path).is_file():
        raise HTTPException(404, "Audio file not available")
    media_type = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}.get(Path(call.source_path).suffix.lower(), "application/octet-stream")
    return FileResponse(call.source_path, media_type=media_type, filename=call.original_filename or "call-audio")
