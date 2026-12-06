"""Code-level checks for LLM interview-prep output.

What is checked: question counts per type, that every question is grounded
(its `based_on` is copied from the job or the profile), no duplicate questions,
a difficulty mix, and that revision topics come from real sources and cover every
missing required skill. What is NOT checked: the wording of the question text and
the prep tip (a question could still mention something outside `based_on`).
"""
import re
from collections import Counter

from src.interview.schema import InterviewPrep
from src.profile.schema import CandidateProfile
from src.skill_gap.baseline import BaselineGap
from src.skill_gap.normalize import strict_key

MAX_TECHNICAL, MAX_ROLE_SPECIFIC = 3, 2
MIN_TOPICS, MAX_TOPICS = 3, 8


def job_skills(job: dict) -> list[str]:
    return list(job.get("required_skills", [])) + list(job.get("preferred_skills", []))


def resume_sources(profile: CandidateProfile) -> list[str]:
    items = [e.degree for e in profile.education]
    items += profile.skills.technical + profile.skills.soft
    items += [x.role for x in profile.experience]
    items += profile.certifications
    return [i for i in items if i and i.strip()]


def expected_counts(profile: CandidateProfile, job: dict) -> dict[str, int]:
    skills = {strict_key(s) for s in job_skills(job)}
    resp = {strict_key(r) for r in job.get("responsibilities", [])}
    return {
        "technical": min(MAX_TECHNICAL, len(skills)),
        "resume_based": 2 if resume_sources(profile) else 0,
        "project_based": 2 if profile.projects else 0,
        "role_specific": min(MAX_ROLE_SPECIFIC, len(resp)),
        "hr": 2,
    }


def allowed_sources(profile: CandidateProfile, job: dict) -> dict[str, list[str]]:
    """The exact strings the LLM may use in `based_on`, per question type."""
    return {
        "technical": job_skills(job),
        "role_specific": list(job.get("responsibilities", [])),
        "project_based": [p.title for p in profile.projects],
        "resume_based": resume_sources(profile),
        "hr": ["general"],
    }


def allowed_topics(profile: CandidateProfile, job: dict, baseline: BaselineGap) -> dict[str, list[str]]:
    return {
        "skill_gap": baseline.missing_required + baseline.missing_preferred,
        "job_requirement": baseline.matched_required + baseline.matched_preferred,
        "project": [p.title for p in profile.projects]
                   + [t for p in profile.projects for t in p.technologies],
    }


def _text_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _short(s: str) -> str:
    return s if len(s) <= 60 else s[:57] + "..."


def validate_interview_prep(prep: InterviewPrep, profile: CandidateProfile, job: dict,
                            baseline: BaselineGap) -> list[str]:
    """Return a list of violations (empty list = valid)."""
    problems: list[str] = []

    if prep.job_id != job["job_id"]:
        problems.append(f"job_id must be {job['job_id']}, got {prep.job_id}")

    # 1. counts per type
    expected = expected_counts(profile, job)
    got = Counter(q.type for q in prep.questions)
    for qtype, n in expected.items():
        if got.get(qtype, 0) != n:
            problems.append(f"need exactly {n} '{qtype}' question(s), got {got.get(qtype, 0)}")

    # 2. grounding of every question
    allowed = {t: {strict_key(x) for x in items if strict_key(x)}
               for t, items in allowed_sources(profile, job).items()}
    for n, q in enumerate(prep.questions, 1):
        key = strict_key(q.based_on)
        if not key or key not in allowed[q.type]:
            problems.append(
                f"question {n} ({q.type}): based_on '{_short(q.based_on)}' is not allowed; "
                f"copy it exactly from the allowed list for {q.type}")

    # 3. duplicates
    seen_q: set[str] = set()
    for q in prep.questions:
        k = _text_key(q.question)
        if k in seen_q:
            problems.append(f"duplicate question: '{_short(q.question)}'")
        seen_q.add(k)
    for qtype in ("technical", "role_specific"):
        keys = [strict_key(q.based_on) for q in prep.questions if q.type == qtype]
        if len(keys) != len(set(keys)):
            problems.append(f"'{qtype}' questions must each use a different based_on")

    # 4. difficulty mix
    if prep.questions and len({q.difficulty for q in prep.questions}) < 2:
        problems.append("use at least two different difficulty levels")

    # 5. revision topics
    n_topics = len(prep.revise_topics)
    if not MIN_TOPICS <= n_topics <= MAX_TOPICS:
        problems.append(f"revise_topics must have {MIN_TOPICS} to {MAX_TOPICS} items, got {n_topics}")
    allowed_t = {r: {strict_key(x) for x in items if strict_key(x)}
                 for r, items in allowed_topics(profile, job, baseline).items()}
    seen_t: set[str] = set()
    gap_topics: set[str] = set()
    for t in prep.revise_topics:
        k = strict_key(t.topic)
        if k in seen_t:
            problems.append(f"topic '{_short(t.topic)}' is listed more than once")
        seen_t.add(k)
        if not k or k not in allowed_t[t.reason]:
            problems.append(f"topic '{_short(t.topic)}' is not allowed for reason '{t.reason}'; "
                            "copy it exactly from the allowed list")
        elif t.reason == "skill_gap":
            gap_topics.add(k)
    for s in baseline.missing_required:
        if strict_key(s) not in gap_topics:
            problems.append(f"missing required skill '{s}' must be a revise topic with reason 'skill_gap'")

    reasons = {t.reason for t in prep.revise_topics}
    if allowed_t["job_requirement"] and "job_requirement" not in reasons:
        problems.append("include at least one revise topic with reason 'job_requirement' "
                        "(a skill the job asks for that the student already lists)")
    if allowed_t["project"] and "project" not in reasons:
        problems.append("include at least one revise topic with reason 'project' "
                        "(a project title or technology from the student's projects)")

    return problems
