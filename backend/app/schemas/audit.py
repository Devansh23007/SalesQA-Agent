from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class CriterionStatus(str, Enum):
    assessed = "assessed"
    insufficient_evidence = "insufficient_evidence"
    not_applicable = "not_applicable"


class Evidence(BaseModel):
    excerpt: str
    segment_ids: list[str] = Field(default_factory=list)
    start_seconds: float | None = None
    end_seconds: float | None = None
    explanation: str = ""


class CriterionResult(BaseModel):
    criterion_id: str
    name: str
    score: float | None = None
    maximum: float = Field(gt=0)
    status: CriterionStatus
    explanation: str = ""
    evidence: list[Evidence] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)


class PotentialComplianceFinding(BaseModel):
    rule_id: str
    severity: Literal["low", "medium", "high", "critical"]
    excerpt: str = Field(min_length=1)
    segment_ids: list[str] = Field(min_length=1)
    explanation: str = Field(min_length=1)


class AuditResult(BaseModel):
    call_id: str
    scorecard_id: str
    scorecard_version: int
    overall_score: float | None
    denominator: float
    total_possible: float = 0
    coverage_percent: float | None = None
    criteria: list[CriterionResult]
    potential_compliance_flags: list[PotentialComplianceFinding] = Field(default_factory=list)
    retrieval_warning: str | None = None
    provider: str
    model: str | None = None
    prompt_version: str = "audit-v1"
    review_status: str = "draft"
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


class CriterionDefinition(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str
    maximum: float = Field(gt=0)
    positive_behaviors: list[str] = Field(default_factory=list)
    negative_behaviors: list[str] = Field(default_factory=list)
    scoring_guidance: str = ""
    required_evidence: bool = True
    applicable_to_all_calls: bool = True
    compliance_critical: bool = False


class ScorecardDefinition(BaseModel):
    name: str
    total_points: float = 100
    denominator_policy: str = "Assessed criterion maxima only; not_applicable and insufficient_evidence are excluded."
    criteria: list[CriterionDefinition] = Field(min_length=1)
