import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from app.core.config import settings
from app.schemas.transcript import CanonicalTranscript, SourceType, SpeakerRole, TranscriptSegment


@lru_cache(maxsize=4)
def _load_model(model_name: str, device: str, compute_type: str):
    from faster_whisper import WhisperModel
    return WhisperModel(model_name, device=device, compute_type=compute_type)


def transcribe_audio(path: str, call_id: str) -> CanonicalTranscript:
    """Transcribe locally with faster-whisper; no speaker identity is inferred."""
    source = Path(path)
    with tempfile.TemporaryDirectory(prefix="salesqa-audio-") as temp_dir:
        normalized = Path(temp_dir) / "normalized.wav"
        subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-i", str(source), "-ac", "1", "-ar", "16000", str(normalized)],
            check=True, capture_output=True, timeout=600,
        )
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(normalized)],
                               check=True, capture_output=True, text=True, timeout=20)
        duration = float(probe.stdout.strip())
        if duration > settings.max_audio_duration_seconds:
            max_minutes = max(1, settings.max_audio_duration_seconds // 60)
            raise ValueError(f"Audio is longer than {max_minutes} minutes")
        model = _load_model(settings.transcription_model, settings.transcription_device, settings.transcription_compute_type)
        segments_iter, info = model.transcribe(str(normalized), vad_filter=True, language=settings.transcription_language)
        segments = []
        clamped_timestamps = 0
        for i, segment in enumerate(segments_iter, 1):
            text = segment.text.strip()
            if not text:
                continue
            raw_start, raw_end = float(segment.start), float(segment.end)
            start = min(max(raw_start, 0.0), duration)
            end = min(max(raw_end, start), duration)
            if start != raw_start or end != raw_end:
                clamped_timestamps += 1
            segments.append(TranscriptSegment(
                segment_id=f"SEG_{i:04d}", speaker_role=SpeakerRole.unknown,
                speaker_label=None, start_seconds=start, end_seconds=end, text=text,
            ))
    if not segments:
        raise ValueError("No speech found in this audio")
    return CanonicalTranscript(call_id=call_id, source_type=SourceType.audio,
        duration_seconds=duration, language=info.language, segments=segments,
        metadata={"transcription_provider": "faster-whisper", "model": settings.transcription_model,
                  "diarization_status": "not_configured", "timestamp_clamped_segments": clamped_timestamps})
