import csv
import io
import json
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.schemas.transcript import CanonicalTranscript, SourceType, SpeakerRole, TranscriptSegment

ROLE_ALIASES = {
    "sales_rep": SpeakerRole.sales_rep,
    "sales rep": SpeakerRole.sales_rep,
    "rep": SpeakerRole.sales_rep,
    "agent": SpeakerRole.sales_rep,
    "customer": SpeakerRole.customer,
    "client": SpeakerRole.customer,
    "other": SpeakerRole.other,
    "unknown": SpeakerRole.unknown,
}


def _role(label: str | None) -> SpeakerRole:
    return ROLE_ALIASES.get((label or "").strip().lower(), SpeakerRole.unknown)


def _segment(index: int, *, speaker: str | None, text: str, start=None, end=None) -> TranscriptSegment:
    return TranscriptSegment(
        segment_id=f"SEG_{index:04d}", speaker_role=_role(speaker), speaker_label=speaker,
        start_seconds=start, end_seconds=end, text=text.strip(),
    )


def parse_transcript(filename: str, content: bytes) -> CanonicalTranscript:
    suffix = Path(filename).suffix.lower()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Transcript must be UTF-8 encoded") from exc
    try:
        if suffix == ".json":
            data = json.loads(text)
            if "segments" in data:
                data["source_type"] = "transcript"
                data.setdefault("metadata", {})
                return CanonicalTranscript.model_validate(data)
            rows = data if isinstance(data, list) else data.get("transcript", [])
            segments = [
                _segment(i, speaker=row.get("speaker_role") or row.get("speaker"), text=row.get("text", ""),
                         start=row.get("start_seconds", row.get("start")), end=row.get("end_seconds", row.get("end")))
                for i, row in enumerate(rows, 1)
            ]
        elif suffix == ".csv":
            reader = csv.DictReader(io.StringIO(text))
            if not reader.fieldnames or not {"speaker", "text"}.issubset(set(reader.fieldnames)):
                raise HTTPException(422, "CSV requires speaker and text columns; start and end are optional")
            rows = list(reader)
            segments = [_segment(i, speaker=r.get("speaker"), text=r.get("text", ""), start=r.get("start") or None, end=r.get("end") or None) for i, r in enumerate(rows, 1)]
        elif suffix == ".txt":
            rows = []
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                match = re.match(r"^([^:]{1,80}):\s*(.+)$", line)
                if not match:
                    raise HTTPException(422, "TXT lines must use explicit 'Speaker: text' labels")
                rows.append((match.group(1).strip(), match.group(2).strip()))
            segments = [_segment(i, speaker=speaker, text=body) for i, (speaker, body) in enumerate(rows, 1)]
        else:
            raise HTTPException(415, "Supported transcript formats are TXT, CSV, and JSON")
        if not segments:
            raise HTTPException(422, "Transcript contains no segments")
        return CanonicalTranscript(source_type=SourceType.transcript, segments=segments,
                                   metadata={"import_filename": Path(filename).name})
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(422, f"Invalid transcript: {exc}") from exc


async def read_upload(upload: UploadFile, max_bytes: int) -> bytes:
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit")
    if not data:
        raise HTTPException(422, "Uploaded file is empty")
    return data


def new_call_id() -> str:
    return str(uuid.uuid4())
