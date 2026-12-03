from typing import Literal

from pydantic import BaseModel, Field


class ScoreChange(BaseModel):
    criterion_id: str
    score: float | None
    explanation: str | None = None


class ReviewRequest(BaseModel):
    decision: Literal["approve", "reject", "save_draft"]
    changes: list[ScoreChange] = Field(default_factory=list)
    note: str | None = None
