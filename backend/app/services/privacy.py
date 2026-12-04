import re

from app.schemas.transcript import CanonicalTranscript

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s().-]*)?(?:\(?\d{3}\)?[\s().-]*)?\d{3}[\s.-]*\d{4}(?!\w)")
_INDIAN_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)")


def _passes_luhn(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _redact_cards(text: str) -> str:
    return _CARD_RE.sub(lambda match: "[REDACTED_CARD]" if _passes_luhn(match.group()) else match.group(), text)


def redact_pii(text: str) -> str:
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _SSN_RE.sub("[REDACTED_SSN]", redacted)
    redacted = _redact_cards(redacted)
    redacted = _INDIAN_PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return _PHONE_RE.sub("[REDACTED_PHONE]", redacted)


def redact_transcript(transcript: CanonicalTranscript) -> CanonicalTranscript:
    copy = transcript.model_copy(deep=True)
    for segment in copy.segments:
        segment.text = redact_pii(segment.text)
    return copy
