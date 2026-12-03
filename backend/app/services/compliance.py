import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ComplianceFlag, ComplianceRule
from app.schemas.transcript import CanonicalTranscript


def _normalize_text(text: str) -> str:
    cleaned = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    return re.sub(r"\s+", " ", cleaned).strip().casefold()


def _rule_matches(required_phrase: str, joined_raw: str, joined_norm: str) -> bool:
    pattern = required_phrase.strip()
    if pattern.lower().startswith("regex:"):
        expr = pattern[6:].strip()
        return bool(expr and re.search(expr, joined_raw, flags=re.IGNORECASE))
    alternatives = [alt.strip() for alt in pattern.split("|") if alt.strip()]
    return any(_normalize_text(alt) in joined_norm for alt in alternatives)


def evaluate_rules(transcript: CanonicalTranscript, rules: list[dict]) -> list[dict]:
    joined_raw = " ".join(segment.text for segment in transcript.segments)
    joined_norm = _normalize_text(joined_raw)
    flags = []
    for rule in rules:
        if not _rule_matches(rule["required_phrase"], joined_raw, joined_norm):
            evidence = {"rule_name": rule["name"], "required_phrase": rule["required_phrase"],
                        "description": "Configured required phrase was not found in the transcript.", "segment_ids": []}
            flags.append({"rule_id": rule["id"], "severity": rule["severity"], "status": "potential", "evidence": evidence})
    return flags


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
        if not isinstance(ids, list) or not ids or any(segment_id not in by_id for segment_id in ids):
            continue
        if not isinstance(candidate.get("explanation"), str) or not candidate["explanation"].strip():
            continue
        evidence_text = " ".join(by_id[segment_id].text for segment_id in ids)
        if not isinstance(excerpt, str) or not excerpt or excerpt not in evidence_text:
            continue
        seen.add(rule_id)
        accepted.append({"rule_id": rule_id, "severity": rule["severity"], "status": "potential",
            "evidence": {"rule_name": rule["name"], "description": candidate["explanation"],
                         "excerpt": excerpt, "segment_ids": ids, "model_identified": True}})
    return accepted


def run_rules(db: Session, audit_id: str, transcript: CanonicalTranscript) -> list[ComplianceFlag]:
    rules = db.scalars(select(ComplianceRule).where(ComplianceRule.is_active.is_(True))).all()
    return [ComplianceFlag(audit_id=audit_id, rule_id=item["rule_id"], severity=item["severity"],
                           status=item["status"], evidence_json=json.dumps(item["evidence"]))
            for item in evaluate_rules(transcript, [{"id": r.id, "name": r.name, "severity": r.severity, "required_phrase": r.required_phrase} for r in rules])]
