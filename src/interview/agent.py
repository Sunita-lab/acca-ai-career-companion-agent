"""Interview Preparation Agent: role-specific questions and a revision plan.

Inputs: the student's profile, one job posting, and the rule-based skill gap.
Output is validated in code (see validate.py) and retried with the violations fed back.
"""
import json
from dataclasses import dataclass

from pydantic import ValidationError

from src.interview.schema import InterviewPrep
from src.interview.validate import (
    allowed_sources, allowed_topics, expected_counts, validate_interview_prep,
)
from src.llm import ask_llm
from src.profile.schema import CandidateProfile
from src.skill_gap.baseline import BaselineGap, baseline_gap

SYSTEM = (
    "You are an interview coach for engineering students applying for internships. "
    "Use only facts present in the student profile and the posting. "
    "Return only valid JSON."
)

PROMPT = """STUDENT PROFILE:
{profile}

INTERNSHIP POSTING:
{job}

SKILL GAP (already computed by code, treat it as ground truth):
MISSING REQUIRED SKILLS: {missing_required}
MISSING PREFERRED SKILLS: {missing_preferred}

QUESTION PLAN. Write exactly these questions. "based_on" must be copied EXACTLY, character for character, from the list given for that type:
{plan}

TYPES: technical = tests knowledge of a skill the job needs; resume_based = about one item in the student's resume; project_based = about one of the student's own projects (decisions, trade-offs, results); role_specific = about one responsibility of the role; hr = general behavioural question (based_on is "general").

Rules for questions:
- Use at least two different difficulty levels (easy, medium, hard) across the questions; a missing skill can be easy or medium (the student may still be learning it).
- Do not repeat a question. Technical questions must use different skills and role_specific questions different responsibilities.
- Do not assume project details that are not in the profile; ask the student to explain them instead. Do not comment on how much detail the profile or the project descriptions contain; speak to the student directly.
- prep_tip: 1 to 2 sentences on what to revise and how to structure the answer.

Rules for revise_topics (3 to 8 items):
- Every missing required skill must appear with reason "skill_gap", spelled exactly as listed above.
- Allowed topics per reason, copied exactly:
{topics}
- Besides the missing skills, include at least one topic with reason "job_requirement" (a skill the job asks for that the student already has and should revise) and, if the student has projects, at least one with reason "project" (a project title or technology to revise before the interview).
- "why": one sentence linking the topic to this job.
- strategy: 2 to 3 sentences on how to prepare for this interview, in order.

Return JSON exactly in this shape:
{{"job_id": "{job_id}", "questions": [{{"type": "technical" | "resume_based" | "project_based" | "role_specific" | "hr", "question": str, "difficulty": "easy" | "medium" | "hard", "based_on": str, "prep_tip": str}}], "revise_topics": [{{"topic": str, "reason": "skill_gap" | "job_requirement" | "project", "why": str}}], "strategy": str}}"""


class InterviewPrepError(RuntimeError):
    """Raised when the LLM output is still invalid after all retries."""

    def __init__(self, message: str, problems: list[str]):
        super().__init__(message)
        self.problems = problems


@dataclass
class InterviewRun:
    prep: InterviewPrep
    baseline: BaselineGap
    attempts: int                      # number of LLM calls
    first_attempt_problems: list[str]  # violations before any retry (used in evaluation)


def _profile_text(p: CandidateProfile) -> str:
    return json.dumps({
        "education": [{"degree": e.degree, "institution": e.institution, "year": e.year}
                      for e in p.education],
        "technical_skills": p.skills.technical,
        "soft_skills": p.skills.soft,
        "projects": [{"title": x.title, "description": x.description,
                      "technologies": x.technologies} for x in p.projects],
        "experience": [{"role": e.role, "organization": e.organization,
                        "description": e.description} for e in p.experience],
        "certifications": p.certifications,
    }, ensure_ascii=False, indent=1)


def _job_text(job: dict) -> str:
    keys = ["job_id", "title", "domain", "description", "responsibilities",
            "required_skills", "preferred_skills"]
    return json.dumps({k: job.get(k) for k in keys}, ensure_ascii=False, indent=1)


def _plan_text(profile: CandidateProfile, job: dict) -> str:
    counts = expected_counts(profile, job)
    sources = allowed_sources(profile, job)
    lines = []
    for qtype, n in counts.items():
        if n == 0:
            lines.append(f"- {qtype}: 0 questions (nothing to ask about)")
        else:
            lines.append(f"- {qtype}: exactly {n} question(s); based_on from: "
                         f"{json.dumps(sources[qtype], ensure_ascii=False)}")
    return "\n".join(lines)


def _topics_text(profile: CandidateProfile, job: dict, baseline: BaselineGap) -> str:
    return "\n".join(f'  - reason "{r}": {json.dumps(items, ensure_ascii=False)}'
                     for r, items in allowed_topics(profile, job, baseline).items())


def prepare_interview(profile: CandidateProfile, job: dict, max_retries: int = 3) -> InterviewRun:
    baseline = baseline_gap(profile, job)
    prompt = PROMPT.format(
        profile=_profile_text(profile),
        job=_job_text(job),
        missing_required=json.dumps(baseline.missing_required, ensure_ascii=False),
        missing_preferred=json.dumps(baseline.missing_preferred, ensure_ascii=False),
        plan=_plan_text(profile, job),
        topics=_topics_text(profile, job, baseline),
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
            prep = InterviewPrep(**json.loads(raw))
            problems = validate_interview_prep(prep, profile, job, baseline)
        except (ValidationError, ValueError, TypeError) as e:
            prep = None
            problems = [f"output is not valid JSON for the required schema: {str(e)[:300]}"]
        if first_problems is None:
            first_problems = list(problems)
        if not problems:
            return InterviewRun(prep, baseline, attempts=attempt,
                                first_attempt_problems=first_problems)

    raise InterviewPrepError(
        f"No valid interview prep for {job['job_id']} after {max_retries} attempts: {problems}",
        problems,
    )
