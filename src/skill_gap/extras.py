"""Extra skill-gap categories computed in code (no LLM).

Definitions (ours, to be stated in the README):
- Partially demonstrated: a required/preferred skill that is listed in the student's
  skills but is not in the technologies of any project. Project descriptions and
  experience text are NOT read.
- Experience gap: compares the job's minimum years with the student's experience
  entries. Durations in free text are not compared (status 'needs_review').
"""
import re

from pydantic import BaseModel

from src.profile.schema import CandidateProfile
from src.skill_gap.normalize import has_skill


def partially_demonstrated(profile: CandidateProfile, job: dict) -> list[str]:
    listed = list(profile.skills.technical)
    in_projects = [t for pr in profile.projects for t in pr.technologies]
    wanted = job.get("required_skills", []) + job.get("preferred_skills", [])
    return [s for s in wanted if has_skill(s, listed) and not has_skill(s, in_projects)]


def min_years_required(text: str | None) -> float | None:
    """Minimum years from text like 'Fresher', '0-1 years', '2+ years', '6 months'."""
    if not text:
        return None
    t = text.lower()
    if "fresher" in t or "no experience" in t:
        return 0.0
    m = re.search(r"(\d+(?:\.\d+)?)", t)
    if not m:
        return None
    value = float(m.group(1))
    if "month" in t and "year" not in t:
        return round(value / 12, 2)
    return value


class ExperienceCheck(BaseModel):
    required_text: str | None
    min_years: float | None
    student_entries: int
    status: str  # no_requirement | gap | needs_review | unknown_requirement


def experience_check(profile: CandidateProfile, job: dict) -> ExperienceCheck:
    text = job.get("experience_required")
    years = min_years_required(text)
    entries = len(profile.experience)
    if years is None:
        status = "unknown_requirement"
    elif years == 0:
        status = "no_requirement"
    elif entries == 0:
        status = "gap"
    else:
        status = "needs_review"
    return ExperienceCheck(required_text=text, min_years=years,
                           student_entries=entries, status=status)