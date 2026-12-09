"""Code-level checks for the tailored resume and cover letter (grounding).

Education, experience and certifications are copied from the profile by code, so the
LLM never writes them. The LLM writes the summary, the skills order, project bullets,
the section order and the cover letter. What is checked: skills and projects exist in
the profile, no new numbers, no job skill that the student lacks is named, bullets only
name technologies of their own project, keywords are real, and the cover letter has the
student's name, the company name, a sensible length and declared projects.
The exact job title may be written in the text even if it contains a skill the student lacks
(for example "NLP Research Intern"); it is removed before the skill check.
What is NOT checked: any invented skill that is not a skill of this job, and tone.
"""
import re

from src.profile.schema import CandidateProfile
from src.resume.schema import TailoredApplication
from src.skill_gap.baseline import student_skills
from src.skill_gap.normalize import strict_key, tokens

MIN_WORDS, MAX_WORDS, MIN_BULLET_CHARS = 120, 280, 15


def job_skills(job: dict) -> list[str]:
    return list(job.get("required_skills", [])) + list(job.get("preferred_skills", []))


def possesses(job_skill: str, mine: list[str]) -> bool:
    """True if the student has the job skill (same name, or all its words are in a student skill)."""
    k, t = strict_key(job_skill), tokens(job_skill)
    return any(strict_key(s) == k or (t and t <= tokens(s)) for s in mine)


def is_relevant(skill: str, jskills: list[str]) -> bool:
    ks, ts = strict_key(skill), tokens(skill)
    return any(strict_key(j) == ks or (tokens(j) and tokens(j) <= ts) for j in jskills)


def mentions(text: str, name: str) -> bool:
    if not name or not name.strip():
        return False
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(name.lower()) + r"(?![a-z0-9])", text.lower()))


def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def expected_sections(profile: CandidateProfile) -> set[str]:
    sections = {"summary"}
    if student_skills(profile):
        sections.add("skills")
    if profile.projects:
        sections.add("projects")
    if profile.education:
        sections.add("education")
    if profile.experience:
        sections.add("experience")
    if profile.certifications:
        sections.add("certifications")
    return sections


def _short(s: str) -> str:
    return s if len(s) <= 60 else s[:57] + "..."


def validate_application(app: TailoredApplication, profile: CandidateProfile, job: dict) -> list[str]:
    """Return a list of violations (empty list = valid)."""
    problems: list[str] = []
    mine = student_skills(profile)
    pool = {strict_key(s) for s in mine if strict_key(s)}
    jskills = job_skills(job)

    if app.job_id != job["job_id"]:
        problems.append(f"job_id must be {job['job_id']}, got {app.job_id}")

    # skills: real, no duplicates, job-relevant skills first
    seen: set[str] = set()
    flags: list[bool] = []
    for s in app.skills:
        k = strict_key(s)
        if k in seen:
            problems.append(f"skill '{_short(s)}' is listed more than once")
        seen.add(k)
        if k not in pool:
            problems.append(f"skill '{_short(s)}' is not in the student's profile; copy skills exactly from the allowed list")
        flags.append(is_relevant(s, jskills))
    if flags != sorted(flags, reverse=True):
        problems.append("list the skills that match the job first, then the other skills")

    # projects: real, no duplicates, bullets grounded in the project
    titles = {strict_key(p.title): p for p in profile.projects}
    if profile.projects and not app.projects:
        problems.append("include at least one project")
    seen_p: set[str] = set()
    for rp in app.projects:
        k = strict_key(rp.title)
        if k in seen_p:
            problems.append(f"project '{_short(rp.title)}' is listed more than once")
        seen_p.add(k)
        src = titles.get(k)
        if src is None:
            problems.append(f"project '{_short(rp.title)}' is not in the student's profile; copy the title exactly")
            continue
        allowed_text = " ".join([src.title, src.description or ""] + src.technologies)
        for b in rp.bullets:
            if len(b.strip()) < MIN_BULLET_CHARS:
                problems.append(f"a bullet of '{_short(rp.title)}' is too short")
            for skill in mine:
                if mentions(b, skill) and not mentions(allowed_text, skill):
                    problems.append(f"a bullet of '{_short(rp.title)}' mentions '{skill}', which is not a "
                                    "technology of that project")

    # text written by the LLM: no new numbers, no job skill the student lacks
    corpus = " ".join([app.summary] + [b for rp in app.projects for b in rp.bullets] + [app.cover_letter])
    new_numbers = sorted(numbers_in(corpus) - numbers_in(profile.model_dump_json()))
    if new_numbers:
        problems.append(f"the text contains numbers that are not in the profile ({', '.join(new_numbers)}); "
                        "do not invent figures")
    # naming the position by its exact title (e.g. "NLP Research Intern") is not a skill claim
    title = (job.get("title") or "").strip()
    claim_text = re.sub(re.escape(title), " ", corpus, flags=re.IGNORECASE) if title else corpus
    for js in jskills:
        if not possesses(js, mine) and mentions(claim_text, js):
            problems.append(f"the text mentions '{js}', which is not in the student's profile; "
                            "do not claim skills the student does not have (the exact job title may be "
                            "written as it is; do not use its words anywhere else)")

    # keywords
    job_keys = {strict_key(j) for j in jskills}
    possessed = [j for j in jskills if possesses(j, mine)]
    for kw in app.keywords_used:
        if strict_key(kw) not in job_keys:
            problems.append(f"keyword '{_short(kw)}' is not a skill of this job")
        elif not possesses(kw, mine):
            problems.append(f"keyword '{_short(kw)}' is not in the student's profile")
        elif not (any(strict_key(kw) == strict_key(s) for s in app.skills) or mentions(corpus, kw)):
            problems.append(f"keyword '{_short(kw)}' does not appear in the resume text")
    need = min(3, len(possessed))
    if len(app.keywords_used) < need:
        problems.append(f"keywords_used must list at least {need} job skills that the student has")

    # sections
    order = list(app.section_order)
    if len(order) != len(set(order)) or set(order) != expected_sections(profile):
        problems.append("section_order must contain each of these sections exactly once: "
                        + ", ".join(sorted(expected_sections(profile))))

    # cover letter
    words = len(app.cover_letter.split())
    if not MIN_WORDS <= words <= MAX_WORDS:
        problems.append(f"the cover letter must have {MIN_WORDS} to {MAX_WORDS} words, got {words}")
    if not mentions(app.cover_letter, profile.name):
        problems.append("the cover letter must be signed with the student's name")
    if not mentions(app.cover_letter, job.get("company", "")):
        problems.append("the cover letter must name the company")
    if profile.projects and not app.letter_projects:
        problems.append("letter_projects must list at least one project mentioned in the cover letter")
    for lp in app.letter_projects:
        if strict_key(lp) not in titles:
            problems.append(f"letter project '{_short(lp)}' is not in the student's profile")
        elif not mentions(app.cover_letter, lp):
            problems.append(f"letter project '{_short(lp)}' is not mentioned in the cover letter")

    return problems