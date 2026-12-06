from pydantic import BaseModel, Field

ALL_SECTIONS = ("summary", "skills", "projects", "education", "experience", "certifications")


class ResumeProject(BaseModel):
    title: str = Field(..., min_length=1)
    bullets: list[str] = Field(..., min_length=1, max_length=3)


class TailoredApplication(BaseModel):
    job_id: str
    summary: str = Field(..., min_length=40)
    skills: list[str] = Field(..., min_length=1)
    projects: list[ResumeProject] = Field(default_factory=list)
    section_order: list[str] = Field(..., min_length=1)
    keywords_used: list[str] = Field(default_factory=list)
    cover_letter: str = Field(..., min_length=300)
    letter_projects: list[str] = Field(default_factory=list)