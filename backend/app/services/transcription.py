import subprocess
import tempfile
from pathlib import Path

from app.core.config import settings
from app.schemas.transcript import CanonicalTranscript, SourceType, SpeakerRole, TranscriptSegment


def transcribe_audio(path: str, call_id: str) -> CanonicalTranscript:
    """Transcribe locally with faster-whisper; no speaker identity is inferred."""
    from faster_whisper import WhisperModel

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
            raise ValueError(f"Audio exceeds the {settings.max_audio_duration_seconds} second duration limit")
        model = WhisperModel(settings.transcription_model, device="cpu", compute_type="int8")
        segments_iter, info = model.transcribe(str(normalized), vad_filter=True)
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
        raise ValueError("Transcription returned no speech segments")
    return CanonicalTranscript(call_id=call_id, source_type=SourceType.audio,
        duration_seconds=duration, language=info.language, segments=segments,
        metadata={"transcription_provider": "faster-whisper", "model": settings.transcription_model,
                  "diarization_status": "not_configured", "timestamp_clamped_segments": clamped_timestamps})
