from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user
from app.database.session import get_db
from app.models import ComplianceRule, User
from app.services.compliance import validate_required_phrase

router = APIRouter(tags=["administration"])


class ComplianceRuleInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(default="compliance", min_length=1, max_length=80)
    required_phrase: str = Field(min_length=1, max_length=500)
    rule_type: Literal["required", "prohibited"] = "required"
    severity: Literal["low", "medium", "high", "critical"] = "medium"

    @field_validator("required_phrase")
    @classmethod
    def valid_required_phrase(cls, value: str) -> str:
        try:
            return validate_required_phrase(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from None


class ComplianceRulePatch(BaseModel):
    is_active: bool


@router.get("/compliance-rules")
def list_compliance_rules(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(ComplianceRule).where(ComplianceRule.owner_id == user.id).order_by(ComplianceRule.name)).all()
    return [{"rule_id": r.id, "name": r.name, "version": r.version, "category": r.category,
             "required_phrase": r.required_phrase, "rule_type": r.rule_type,
             "severity": r.severity, "is_active": r.is_active} for r in rows]


@router.post("/compliance-rules", status_code=201)
def create_compliance_rule(payload: ComplianceRuleInput, db: Session = Depends(get_db),
                           user: User = Depends(current_user)):
    previous = db.scalar(select(ComplianceRule).where(ComplianceRule.owner_id == user.id,
        ComplianceRule.name == payload.name.strip()).order_by(ComplianceRule.version.desc()))
    rule = ComplianceRule(owner_id=user.id, name=payload.name.strip(), version=(previous.version + 1 if previous else 1),
                          category=payload.category.strip(), required_phrase=payload.required_phrase.strip(),
                          rule_type=payload.rule_type,
                          severity=payload.severity, is_active=True)
    if previous:
        previous.is_active = False
    db.add(rule); db.commit()
    return {"rule_id": rule.id, "name": rule.name, "version": rule.version, "category": rule.category,
            "required_phrase": rule.required_phrase, "rule_type": rule.rule_type,
            "severity": rule.severity, "is_active": rule.is_active}


@router.patch("/compliance-rules/{rule_id}")
def toggle_compliance_rule(rule_id: str, payload: ComplianceRulePatch, db: Session = Depends(get_db),
                           user: User = Depends(current_user)):
    rule = db.scalar(select(ComplianceRule).where(ComplianceRule.id == rule_id, ComplianceRule.owner_id == user.id))
    if not rule:
        raise HTTPException(404, "Compliance rule not found")
    rule.is_active = payload.is_active
    db.commit()
    return {"rule_id": rule.id, "is_active": rule.is_active}
