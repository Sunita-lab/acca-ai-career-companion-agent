from typing import Literal

from pydantic import BaseModel, Field


class GapItem(BaseModel):
    skill: str = Field(..., min_length=1)
    importance: Literal["required", "preferred"]
    priority: int = Field(..., ge=1)  # 1 = learn first
    why_it_matters: str = Field(..., min_length=10)
    learning_steps: list[str] = Field(..., min_length=2)
    project_idea: str = Field(..., min_length=15)


class GapAnalysis(BaseModel):
    job_id: str
    gaps: list[GapItem] = Field(default_factory=list)
    summary: str = Field(..., min_length=20)