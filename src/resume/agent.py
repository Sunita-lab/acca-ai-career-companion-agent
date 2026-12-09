"""Resume and Cover Letter Customization Agent.

The LLM writes the summary, skills order, project bullets, section order and cover letter.
Everything is validated in code (see validate.py) and retried with the violations fed back.
Education, experience and certifications are copied from the profile by render_resume().
"""
import json
from dataclasses import dataclass

from pydantic import ValidationError

from src.llm import ask_llm
from src.profile.schema import CandidateProfile
from src.resume.render import render_resume
from src.resume.schema import TailoredApplication
from src.resume.validate import expected_sections, job_skills, possesses, validate_application
from src.skill_gap.baseline import student_skills

SYSTEM = (
    "You write tailored internship application materials for engineering students. "
    "Use only facts present in the student profile. Never invent skills, tools, results, "
    "numbers, employers or degrees. Return only valid JSON."
)

PROMPT = """STUDENT PROFILE:
{profile}

INTERNSHIP POSTING:
{job}

ALLOWED STUDENT SKILLS (copy spellings exactly): {skills}
PROJECT TITLES (copy exactly): {projects}
JOB SKILLS THE STUDENT HAS: {has}
JOB SKILLS THE STUDENT DOES NOT HAVE (never name these anywhere): {lacks}
SECTIONS (use each exactly once in section_order): {sections}

Rules:
- summary: 2 to 3 sentences about the student's degree and two or three skills from the "has" list that fit this job.
- skills: only from ALLOWED STUDENT SKILLS, no duplicates, the skills that match this job first.
- projects: include every project, the most relevant first. 1 to 3 bullets per project, each starting with an action verb. A bullet may use only that project's title, description and technologies. Do not name a technology of another project. Do not invent results, numbers, users, datasets or tools.
- keywords_used: job skills from the "has" list that appear in your skills, summary, bullets or cover letter (at least {min_keywords}, spelled as in the "has" list).
- section_order: the sections above, most useful for this job first.
- cover_letter: {min_words} to {max_words} words, plain text. Start with "Dear Hiring Team at {company},". Connect one or two named projects to the job's responsibilities, mention only skills from the "has" list, end with "Sincerely," and the student's name "{name}". Use no numbers except those in the profile. Do not name any skill from the "does not have" list; if the student lacks something, simply do not mention it. You may name the position by its exact title "{title}"; do not use the words of the title anywhere else.
- letter_projects: the exact titles of the projects named in the cover letter.

Return JSON exactly in this shape:
{{"job_id": "{job_id}", "summary": str, "skills": [str], "projects": [{{"title": str, "bullets": [str]}}], "section_order": [str], "keywords_used": [str], "cover_letter": str, "letter_projects": [str]}}"""


class ApplicationError(RuntimeError):
    """Raised when the LLM output is still invalid after all retries."""

    def __init__(self, message: str, problems: list[str]):
        super().__init__(message)
        self.problems = problems


@dataclass
class ApplicationRun:
    app: TailoredApplication
    resume_text: str
    attempts: int                      # number of LLM calls
    first_attempt_problems: list[str]  # violations before any retry (used in evaluation)


def _profile_text(p: CandidateProfile) -> str:
    return json.dumps({
        "name": p.name,
        "education": [{"degree": e.degree, "institution": e.institution, "year": e.year, "score": e.score}
                      for e in p.education],
        "technical_skills": p.skills.technical,
        "soft_skills": p.skills.soft,
        "projects": [{"title": x.title, "description": x.description, "technologies": x.technologies}
                     for x in p.projects],
        "experience": [{"role": e.role, "organization": e.organization, "duration": e.duration,
                        "description": e.description} for e in p.experience],
        "certifications": p.certifications,
    }, ensure_ascii=False, indent=1)


def _job_text(job: dict) -> str:
    keys = ["job_id", "title", "company", "domain", "description", "responsibilities",
            "required_skills", "preferred_skills"]
    return json.dumps({k: job.get(k) for k in keys}, ensure_ascii=False, indent=1)


def _unique(items: list[str]) -> list[str]:
    seen, out = set(), []
    for i in items:
        if i.lower() not in seen:
            seen.add(i.lower())
            out.append(i)
    return out


def tailor_application(profile: CandidateProfile, job: dict, max_retries: int = 3) -> ApplicationRun:
    mine = student_skills(profile)
    jskills = job_skills(job)
    has = [s for s in jskills if possesses(s, mine)]
    lacks = [s for s in jskills if not possesses(s, mine)]
    prompt = PROMPT.format(
        profile=_profile_text(profile),
        job=_job_text(job),
        skills=json.dumps(_unique(mine), ensure_ascii=False),
        projects=json.dumps([p.title for p in profile.projects], ensure_ascii=False),
        has=json.dumps(has, ensure_ascii=False),
        lacks=json.dumps(lacks, ensure_ascii=False),
        sections=json.dumps(sorted(expected_sections(profile))),
        min_keywords=min(3, len(has)),
        min_words=120, max_words=280,
        company=job.get("company", "the company"),
        title=job.get("title", "the internship"),
        name=profile.name,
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
            app = TailoredApplication(**json.loads(raw))
            problems = validate_application(app, profile, job)
        except (ValidationError, ValueError, TypeError) as e:
            app = None
            problems = [f"output is not valid JSON for the required schema: {str(e)[:300]}"]
        if first_problems is None:
            first_problems = list(problems)
        if not problems:
            return ApplicationRun(app, render_resume(profile, app), attempts=attempt,
                                  first_attempt_problems=first_problems)

    raise ApplicationError(
        f"No valid application for {job['job_id']} after {max_retries} attempts: {problems}",
        problems,
    )