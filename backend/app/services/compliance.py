import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ComplianceFlag, ComplianceRule
from app.schemas.transcript import CanonicalTranscript

logger = logging.getLogger(__name__)


def _normalize_text(text: str) -> str:
    cleaned = (text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
               .replace("—", "-").replace("–", "-"))
    return re.sub(r"\s+", " ", cleaned).strip().casefold()


def _rule_matches(required_phrase: str, joined_raw: str, joined_norm: str) -> bool | None:
    pattern = required_phrase.strip()
    if pattern.lower().startswith("regex:"):
        expr = pattern[6:].strip()
        if not expr:
            return False
        try:
            return bool(re.search(expr, joined_raw, flags=re.IGNORECASE))
        except re.error as exc:
            logger.warning("Skipping compliance rule with invalid legacy regex (%s)", type(exc).__name__)
            return None
    alternatives = [alt.strip() for alt in pattern.split("|") if alt.strip()]
    return any(_normalize_text(alt) in joined_norm for alt in alternatives)


def evaluate_rules(transcript: CanonicalTranscript, rules: list[dict]) -> list[dict]:
    allowed_roles = {"sales_rep"}
    if transcript.source_type.value == "audio":
        allowed_roles.add("unknown")
    rep_segments = [segment for segment in transcript.segments if segment.speaker_role.value in allowed_roles]
    joined_raw = " ".join(segment.text for segment in rep_segments)
    joined_norm = _normalize_text(joined_raw)
    flags = []
    for rule in rules:
        matched = _rule_matches(rule["required_phrase"], joined_raw, joined_norm)
        if matched is None:
            continue
        rule_type = rule.get("rule_type", "required")
        violation = not matched if rule_type == "required" else matched
        if violation:
            message = ("Required wording was not verified in a representative segment."
                       if rule_type == "required" else "Prohibited wording was found in a representative segment.")
            evidence = {"rule_name": rule["name"], "required_phrase": rule["required_phrase"],
                        "description": message, "segment_ids": []}
            flags.append({"rule_id": rule["id"], "severity": rule["severity"], "status": "potential", "evidence": evidence})
    return flags


def validate_required_phrase(required_phrase: str) -> str:
    """Validate configured compliance wording before it is persisted."""
    phrase = required_phrase.strip()
    if not phrase:
        raise ValueError("Required phrase cannot be empty")
    if phrase.lower().startswith("regex:"):
        expression = phrase[6:].strip()
        if not expression:
            raise ValueError("A regex rule must include a pattern after 'regex:'")
        try:
            re.compile(expression, flags=re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"Invalid compliance regex: {exc}") from None
    return phrase


def validate_model_flags(candidates: list[dict], transcript: CanonicalTranscript, rules: list[dict]) -> list[dict]:
    """Keep only model suggestions tied to an active rule and exact transcript evidence."""
    by_id = {segment.segment_id: segment for segment in transcript.segments}
    configured = {rule["id"]: rule for rule in rules}
    accepted = []
    seen: set[str] = set()
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        rule_id = candidate.get("rule_id")
        if not isinstance(rule_id, str):
            continue
        rule = configured.get(rule_id)
        ids = candidate.get("segment_ids") or []
        excerpt = candidate.get("excerpt")
        if not rule or rule_id in seen or candidate.get("severity") != rule["severity"]:
            continue
        if (not isinstance(ids, list) or not ids
                or any(not isinstance(segment_id, str) or segment_id not in by_id for segment_id in ids)):
            continue
        if not isinstance(candidate.get("explanation"), str) or not candidate["explanation"].strip():
            continue
        evidence_text = " ".join(by_id[segment_id].text for segment_id in ids)
        if any(by_id[segment_id].speaker_role.value != "sales_rep" for segment_id in ids):
            continue
        normalized_excerpt = _normalize_text(excerpt) if isinstance(excerpt, str) else ""
        if (len(normalized_excerpt) < 20 and len(normalized_excerpt.split()) < 4) or not normalized_excerpt:
            continue
        if normalized_excerpt not in _normalize_text(evidence_text):
            continue
        seen.add(rule_id)
        accepted.append({"rule_id": rule_id, "severity": rule["severity"], "status": "potential",
            "evidence": {"rule_name": rule["name"], "description": candidate["explanation"],
                         "excerpt": excerpt, "segment_ids": ids, "model_identified": True}})
    return accepted


def run_rules(db: Session, audit_id: str, transcript: CanonicalTranscript, owner_id: str) -> list[ComplianceFlag]:
    rules = db.scalars(select(ComplianceRule).where(
        ComplianceRule.owner_id == owner_id, ComplianceRule.is_active.is_(True))).all()
    return [ComplianceFlag(audit_id=audit_id, rule_id=item["rule_id"], severity=item["severity"],
                           status=item["status"], evidence_json=json.dumps(item["evidence"]))
            for item in evaluate_rules(transcript, [{"id": r.id, "name": r.name, "severity": r.severity,
                "required_phrase": r.required_phrase, "rule_type": r.rule_type} for r in rules])]
