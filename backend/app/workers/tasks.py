import logging

from app.database.session import SessionLocal
from app.models import Call, ProcessingJob
from app.schemas.transcript import CanonicalTranscript
from app.services.transcription import transcribe_audio
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=2, autoretry_for=(TimeoutError,), retry_backoff=True)
def transcribe_call(self, job_id: str) -> dict[str, str]:
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if not job or not job.call_id:
            raise ValueError("Processing job or call not found")
        call = db.get(Call, job.call_id)
        if not call or not call.source_path:
            raise ValueError("Audio source not found")
        try:
            job.status, job.stage = "processing", "transcribing"
            db.commit()
            transcript = transcribe_audio(call.source_path, call.id)
            call.transcript_json = transcript.model_dump_json()
            job.status, job.stage = "completed", "awaiting_review"
            db.commit()
            return {"job_id": job_id, "status": job.status}
        except Exception as exc:
            db.rollback()
            job = db.get(ProcessingJob, job_id)
            if job:
                job.status, job.stage, job.error_message = "failed", "failed", f"Transcription failed ({type(exc).__name__}); check worker logs."
                db.commit()
            logger.exception("Audio transcription failed for job %s", job_id)
            raise
