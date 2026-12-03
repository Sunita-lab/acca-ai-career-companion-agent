"""Education and qualification check: LLM verdicts, validated in code, with retry."""
import json
from dataclasses import dataclass

from pydantic import ValidationError

from src.llm import ask_llm
from src.profile.schema import CandidateProfile
from src.skill_gap.qualification import (
    QualificationCheck, expected_requirements, validate_qualification_check,
)

SYSTEM = (
    "You check a student profile against the education and qualification requirements "
    "of ONE internship posting. Use only facts present in the profile. "
    "Return only valid JSON."
)

PROMPT = """STUDENT PROFILE:
{profile}

REQUIREMENTS OF THE POSTING (job {job_id}):
{requirements}

Rules:
- "checks" must contain exactly one entry per requirement above. Copy "requirement" and "kind" exactly as given. Do not add or skip any.
- verdict:
  - "met": the profile clearly shows it.
  - "partly_shown": the profile shows a related or partial match, but not all of it.
  - "not_shown": the profile has no evidence for it. This does not mean the student lacks it, only that the profile does not show it.
- evidence: for "met" and "partly_shown", copy ONE item exactly as written in the profile (one degree, one skill, one project title, one technology, or one full sentence from a project description). Do not combine several items and do not paraphrase. For "not_shown" use null.
- Education: compare the degree and field only. "Related" fields are a judgement call; if you are unsure, use "partly_shown" and explain in the note.
- The profile lists no soft skills and no certifications unless they appear above, so requirements about them are "not_shown".
- note: one sentence explaining the verdict.

Return JSON exactly in this shape:
{{"job_id": "{job_id}", "checks": [{{"requirement": str, "kind": "education" | "qualification", "verdict": "met" | "partly_shown" | "not_shown", "evidence": str | null, "note": str}}]}}"""


class QualificationError(RuntimeError):
    """Raised when the LLM output is still invalid after all retries."""

    def __init__(self, message: str, problems: list[str]):
        super().__init__(message)
        self.problems = problems


@dataclass
class QualificationRun:
    result: QualificationCheck
    attempts: int                      # LLM calls made (0 = nothing to check)
    first_attempt_problems: list[str]  # violations before any retry


def _profile_text(p: CandidateProfile) -> str:
    return json.dumps({
        "education": [{"degree": e.degree, "institution": e.institution,
                       "year": e.year, "score": e.score} for e in p.education],
        "technical_skills": p.skills.technical,
        "soft_skills": p.skills.soft,
        "projects": [{"title": x.title, "description": x.description,
                      "technologies": x.technologies} for x in p.projects],
        "experience": [{"role": e.role, "organization": e.organization,
                        "duration": e.duration, "description": e.description}
                       for e in p.experience],
        "certifications": p.certifications,
    }, ensure_ascii=False, indent=1)


def check_qualifications(profile: CandidateProfile, job: dict,
                         max_retries: int = 3) -> QualificationRun:
    reqs = expected_requirements(job)
    if not reqs:
        empty = QualificationCheck(job_id=job["job_id"], checks=[])
        return QualificationRun(empty, attempts=0, first_attempt_problems=[])

    prompt = PROMPT.format(
        profile=_profile_text(profile),
        requirements=json.dumps([{"kind": k, "requirement": t} for k, t in reqs],
                                ensure_ascii=False, indent=1),
        job_id=job["job_id"],
    )
    problems: list[str] = []
    first_problems: list[str] | None = None

    for attempt in range(1, max_retries + 1):
        full_prompt = prompt
        if problems:
            full_prompt += (
                "\n\nYour previous answer had these problems:\n- "
                + "\n- ".join(problems)
                + "\nFix all of them and return valid JSON only."
            )
        raw = ask_llm(full_prompt, system=SYSTEM, json_mode=True, temperature=0.0)
        try:
            result = QualificationCheck(**json.loads(raw))
            problems = validate_qualification_check(result, job, profile)
        except (ValidationError, ValueError, TypeError) as e:
            result = None
            problems = [f"output is not valid JSON for the required schema: {str(e)[:300]}"]
        if first_problems is None:
            first_problems = list(problems)
        if not problems:
            return QualificationRun(result, attempts=attempt,
                                    first_attempt_problems=first_problems)

    raise QualificationError(
        f"No valid qualification check for {job['job_id']} after {max_retries} attempts: {problems}",
        problems,
    )