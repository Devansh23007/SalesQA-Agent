import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ComplianceFlag, ComplianceRule
from app.schemas.transcript import CanonicalTranscript


def evaluate_rules(transcript: CanonicalTranscript, rules: list[dict]) -> list[dict]:
    joined = " ".join(segment.text for segment in transcript.segments)
    flags = []
    for rule in rules:
        if rule["required_phrase"].casefold() not in joined.casefold():
            evidence = {"rule_name": rule["name"], "required_phrase": rule["required_phrase"],
                        "description": "Configured required phrase was not found in the transcript.", "segment_ids": []}
            flags.append({"rule_id": rule["id"], "severity": rule["severity"], "status": "potential", "evidence": evidence})
    return flags


def run_rules(db: Session, audit_id: str, transcript: CanonicalTranscript) -> list[ComplianceFlag]:
    rules = db.scalars(select(ComplianceRule).where(ComplianceRule.is_active.is_(True))).all()
    return [ComplianceFlag(audit_id=audit_id, rule_id=item["rule_id"], severity=item["severity"],
                           status=item["status"], evidence_json=json.dumps(item["evidence"]))
            for item in evaluate_rules(transcript, [{"id": r.id, "name": r.name, "severity": r.severity, "required_phrase": r.required_phrase} for r in rules])]
