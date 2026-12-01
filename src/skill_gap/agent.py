"""Skill Gap Agent: rule-based baseline + LLM advice, with validation and retry."""
import json
from dataclasses import dataclass

from pydantic import ValidationError

from src.llm import ask_llm
from src.profile.schema import CandidateProfile
from src.skill_gap.baseline import BaselineGap, baseline_gap
from src.skill_gap.schema import GapAnalysis
from src.skill_gap.validate import validate_gap_analysis

NO_GAP_SUMMARY = "No skill gaps: the student already covers all required and preferred skills for this job."

SYSTEM = (
    "You are a career coach for engineering students. Analyse the skill gap between "
    "a student and ONE internship posting. Use only facts present in the student "
    "profile and the posting. Return only valid JSON."
)

PROMPT = """STUDENT PROFILE:
{profile}

INTERNSHIP POSTING:
{job}

SKILL GAP (already computed by code, treat it as ground truth):
MISSING REQUIRED SKILLS: {missing_required}
MISSING PREFERRED SKILLS: {missing_preferred}
SKILLS THE STUDENT ALREADY HAS FOR THIS JOB: {matched}

Rules:
- "gaps" must contain exactly one entry for each skill in the two missing lists above, spelled exactly as listed. Do not add any other skill and do not skip any.
- importance is "required" for skills from the first list and "preferred" for the second.
- priority is a unique integer 1..N (1 = learn first). All required skills come before preferred ones. Within the same importance, put foundations first.
- why_it_matters: one sentence based only on the posting's responsibilities, description or skill lists. If the posting does not mention a concrete use for the skill, say that it is listed as a required or preferred skill for the role. Do not invent duties.
- learning_steps: 2 to 4 concrete, ordered steps.
- project_idea: one small project (doable in 1-2 weeks). Prefer building on one of the student's existing projects, but do not force a connection: if no existing project fits naturally, propose a small standalone project that uses the student's existing skills. Do not base more than two ideas on the same existing project. Name the skills or projects it builds on. Never say the student already knows a missing skill.
- summary: 2-3 sentences about the student's overall readiness for this job.

Return JSON exactly in this shape:
{{"job_id": "{job_id}", "gaps": [{{"skill": str, "importance": "required" | "preferred", "priority": int, "why_it_matters": str, "learning_steps": [str], "project_idea": str}}], "summary": str}}"""


class GapAnalysisError(RuntimeError):
    """Raised when the LLM output is still invalid after all retries."""

    def __init__(self, message: str, problems: list[str]):
        super().__init__(message)
        self.problems = problems


@dataclass
class GapRun:
    analysis: GapAnalysis
    baseline: BaselineGap
    attempts: int                    # number of LLM calls (0 = no gaps, LLM not needed)
    first_attempt_problems: list[str]  # violations before any retry (used in evaluation)


def _profile_text(p: CandidateProfile) -> str:
    return json.dumps({
        "technical_skills": p.skills.technical,
        "projects": [{"title": x.title, "description": x.description,
                      "technologies": x.technologies} for x in p.projects],
        "experience": [{"role": e.role, "organization": e.organization} for e in p.experience],
        "education": [e.degree for e in p.education],
    }, ensure_ascii=False, indent=1)


def _job_text(job: dict) -> str:
    keys = ["job_id", "title", "domain", "description", "responsibilities",
            "required_skills", "preferred_skills"]
    return json.dumps({k: job.get(k) for k in keys}, ensure_ascii=False, indent=1)


def _build_prompt(profile: CandidateProfile, job: dict, b: BaselineGap) -> str:
    return PROMPT.format(
        profile=_profile_text(profile),
        job=_job_text(job),
        missing_required=json.dumps(b.missing_required),
        missing_preferred=json.dumps(b.missing_preferred),
        matched=json.dumps(b.matched_required + b.matched_preferred),
        job_id=b.job_id,
    )


def analyze_gap(profile: CandidateProfile, job: dict, max_retries: int = 3) -> GapRun:
    baseline = baseline_gap(profile, job)

    if not (baseline.missing_required or baseline.missing_preferred):
        empty = GapAnalysis(job_id=baseline.job_id, gaps=[], summary=NO_GAP_SUMMARY)
        return GapRun(empty, baseline, attempts=0, first_attempt_problems=[])

    prompt = _build_prompt(profile, job, baseline)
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
            analysis = GapAnalysis(**json.loads(raw))
            problems = validate_gap_analysis(analysis, baseline)
        except (ValidationError, ValueError, TypeError) as e:
            analysis = None
            problems = [f"output is not valid JSON for the required schema: {str(e)[:300]}"]
        if first_problems is None:
            first_problems = list(problems)
        if not problems:
            return GapRun(analysis, baseline, attempts=attempt,
                          first_attempt_problems=first_problems)

    raise GapAnalysisError(
        f"No valid gap analysis for {baseline.job_id} after {max_retries} attempts: {problems}",
        problems,
    )