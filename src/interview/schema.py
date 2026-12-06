from typing import Literal

from pydantic import BaseModel, Field

QuestionType = Literal["technical", "resume_based", "project_based", "role_specific", "hr"]


class InterviewQuestion(BaseModel):
    type: QuestionType
    question: str = Field(..., min_length=15)
    difficulty: Literal["easy", "medium", "hard"]
    based_on: str = Field(..., min_length=1)  # what the question is grounded in
    prep_tip: str = Field(..., min_length=20)


class RevisionTopic(BaseModel):
    topic: str = Field(..., min_length=1)
    reason: Literal["skill_gap", "job_requirement", "project"]
    why: str = Field(..., min_length=10)


class InterviewPrep(BaseModel):
    job_id: str
    questions: list[InterviewQuestion] = Field(default_factory=list)
    revise_topics: list[RevisionTopic] = Field(default_factory=list)
    strategy: str = Field(..., min_length=30)