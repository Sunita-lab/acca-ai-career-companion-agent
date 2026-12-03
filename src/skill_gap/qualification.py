"""Education and qualification check: schema and code validator (no LLM in this file).

The LLM gives a verdict per requirement. Code checks that every requirement is real
(copied from the posting, none missing) and that the evidence is text from the profile.
It cannot check that the evidence really supports the requirement.
"""
import re
from typing import Literal

from pydantic import BaseModel, Field

from src.profile.schema import CandidateProfile


class RequirementCheck(BaseModel):
    requirement: str = Field(..., min_length=3)
    kind: Literal["education", "qualification"]
    verdict: Literal["met", "partly_shown", "not_shown"]
    evidence: str | None = None
    note: str = Field(..., min_length=10)


class QualificationCheck(BaseModel):
    job_id: str
    checks: list[RequirementCheck] = Field(default_factory=list)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip().strip(" .,;:")


def _short(s: str) -> str:
    return s if len(s) <= 80 else s[:77] + "..."


def expected_requirements(job: dict) -> list[tuple[str, str]]:
    """(kind, text) pairs taken from the posting."""
    out = []
    edu = job.get("education_required")
    if edu and edu.strip():
        out.append(("education", edu.strip()))
    for q in job.get("qualifications", []):
        if q and q.strip():
            out.append(("qualification", q.strip()))
    return out


def profile_evidence_text(p: CandidateProfile) -> str:
    parts = []
    for e in p.education:
        parts += [e.degree, e.institution, e.year or "", e.score or ""]
    parts += p.skills.technical + p.skills.soft
    for pr in p.projects:
        parts += [pr.title, pr.description or ""] + pr.technologies
    for x in p.experience:
        parts += [x.role, x.organization, x.duration or "", x.description or ""]
    parts += p.certifications
    return " | ".join(_norm(x) for x in parts if x)


def validate_qualification_check(result: QualificationCheck, job: dict,
                                 profile: CandidateProfile) -> list[str]:
    """Return a list of violations (empty list = valid)."""
    problems: list[str] = []
    if result.job_id != job["job_id"]:
        problems.append(f"job_id must be {job['job_id']}, got {result.job_id}")

    expected = {_norm(text): kind for kind, text in expected_requirements(job)}
    text_pool = profile_evidence_text(profile)

    seen: set[str] = set()
    for c in result.checks:
        k = _norm(c.requirement)
        if k in seen:
            problems.append(f"requirement '{_short(c.requirement)}' is listed more than once")
        seen.add(k)
        if k not in expected:
            problems.append(f"'{_short(c.requirement)}' is not a requirement of this posting; "
                            "copy each requirement exactly as written in the posting")
        elif c.kind != expected[k]:
            problems.append(f"'{_short(c.requirement)}' kind must be '{expected[k]}', got '{c.kind}'")

        if c.verdict in ("met", "partly_shown"):
            if not c.evidence or not _norm(c.evidence):
                problems.append(f"'{_short(c.requirement)}' needs evidence copied from the profile")
            elif _norm(c.evidence) not in text_pool:
                problems.append(f"evidence '{_short(c.evidence)}' is not text from the profile; "
                                "copy it exactly")
        elif c.evidence and _norm(c.evidence):
            problems.append(f"'{_short(c.requirement)}' is not_shown, so evidence must be empty")

    for kind, text in expected_requirements(job):
        if _norm(text) not in seen:
            problems.append(f"requirement '{_short(text)}' is not covered in checks")
    return problems