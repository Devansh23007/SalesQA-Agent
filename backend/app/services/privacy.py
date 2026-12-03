import re

from app.schemas.transcript import CanonicalTranscript

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}(?!\w)")


def redact_pii(text: str) -> str:
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _SSN_RE.sub("[REDACTED_SSN]", redacted)
    redacted = _CARD_RE.sub("[REDACTED_CARD]", redacted)
    return _PHONE_RE.sub("[REDACTED_PHONE]", redacted)


def redact_transcript(transcript: CanonicalTranscript) -> CanonicalTranscript:
    copy = transcript.model_copy(deep=True)
    for segment in copy.segments:
        segment.text = redact_pii(segment.text)
    return copy
