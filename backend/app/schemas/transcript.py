from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SpeakerRole(str, Enum):
    sales_rep = "sales_rep"
    customer = "customer"
    other = "other"
    unknown = "unknown"


class SourceType(str, Enum):
    audio = "audio"
    transcript = "transcript"


class TranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    segment_id: str = Field(min_length=1)
    speaker_role: SpeakerRole = SpeakerRole.unknown
    speaker_label: str | None = None
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, ge=0)
    text: str = Field(min_length=1)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.start_seconds is not None and self.end_seconds is not None and self.end_seconds < self.start_seconds:
            raise ValueError("end_seconds must be greater than or equal to start_seconds")
        return self


class CanonicalTranscript(BaseModel):
    model_config = ConfigDict(extra="forbid")
    call_id: str | None = None
    source_type: SourceType = SourceType.transcript
    duration_seconds: float | None = Field(default=None, ge=0)
    language: str | None = None
    segments: list[TranscriptSegment] = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_segments(self):
        ids = [segment.segment_id for segment in self.segments]
        if len(ids) != len(set(ids)):
            raise ValueError("segment_id values must be unique")
        if self.duration_seconds is not None:
            for segment in self.segments:
                if segment.end_seconds is not None and segment.end_seconds > self.duration_seconds:
                    raise ValueError("segment timestamp exceeds transcript duration")
        return self


class TranscriptImportResponse(BaseModel):
    call_id: str
    transcript: CanonicalTranscript
