from typing import Literal

from pydantic import BaseModel, Field


class ScoreChange(BaseModel):
    criterion_id: str
    score: float | None
    explanation: str | None = None


class ReviewRequest(BaseModel):
    decision: Literal["approve", "reject", "save_draft"]
    changes: list[ScoreChange] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=2000)
    acknowledge_low_coverage: bool = False


class FlagReviewRequest(BaseModel):
    decision: Literal["confirmed", "dismissed"]
    note: str = Field(min_length=1, max_length=2000)
