"""Rule-based skill gap: plain set difference between student and job skills."""
from pydantic import BaseModel

from src.profile.schema import CandidateProfile
from src.skill_gap.normalize import has_skill


class BaselineGap(BaseModel):
    job_id: str
    title: str
    matched_required: list[str]
    missing_required: list[str]
    matched_preferred: list[str]
    missing_preferred: list[str]
    required_coverage: float | None
    preferred_coverage: float | None


def student_skills(profile: CandidateProfile) -> list[str]:
    skills = list(profile.skills.technical)
    for pr in profile.projects:
        skills += pr.technologies
    return skills


def _coverage(matched: list[str], total: list[str]) -> float | None:
    return round(len(matched) / len(total), 2) if total else None


def baseline_gap(profile: CandidateProfile, job: dict, lenient: bool = True) -> BaselineGap:
    mine = student_skills(profile)
    required = job.get("required_skills", [])
    preferred = job.get("preferred_skills", [])
    m_req = [s for s in required if has_skill(s, mine, lenient)]
    m_pref = [s for s in preferred if has_skill(s, mine, lenient)]
    return BaselineGap(
        job_id=job["job_id"],
        title=job.get("title", ""),
        matched_required=m_req,
        missing_required=[s for s in required if s not in m_req],
        matched_preferred=m_pref,
        missing_preferred=[s for s in preferred if s not in m_pref],
        required_coverage=_coverage(m_req, required),
        preferred_coverage=_coverage(m_pref, preferred),
    )