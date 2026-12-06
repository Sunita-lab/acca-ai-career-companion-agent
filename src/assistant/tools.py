"""Tools of the Career Assistant. Each tool wraps an existing agent or a code-only helper.

Tools that need no AI (recommend, compare, details) use retrieval and the rule-based skill gap,
so they cost no LLM quota. Heavy tools (explain_match, skill_gap, interview_prep,
tailor_application) make LLM calls through the existing agents.
"""
from src.assistant.session import Session
from src.interview.agent import prepare_interview
from src.matching.retrieve import retrieve_for_profile
from src.matching.score import score_job
from src.rag.search import search_jobs
from src.resume.agent import tailor_application
from src.skill_gap.agent import analyze_gap
from src.skill_gap.baseline import baseline_gap
from src.skill_gap.extras import experience_check, partially_demonstrated

TOOL_SPECS = {
    "search_internships": 'args {"query": str, "k": int 1-8 optional}. Search the internship knowledge base by free text (role, skill, domain, city). No AI scoring.',
    "recommend_internships": 'args {"k": int 1-8 optional}. Internships that fit the student, ranked by how many required skills the student already has. Use for "which internships suit me".',
    "explain_match": 'args {"job_id": str}. AI match score 0-100 with matched skills, missing skills and reasoning for ONE job. Use for "why is this a good or poor match".',
    "skill_gap": 'args {"job_id": str}. What the student is missing for ONE job, with priority, learning steps and a project idea.',
    "interview_prep": 'args {"job_id": str}. Interview questions of five types and a revision plan for ONE job.',
    "tailor_application": 'args {"job_id": str}. Tailored resume and cover letter for ONE job.',
    "compare_jobs": 'args {"job_ids": [str, str] or [str, str, str]}. Side-by-side comparison of 2 or 3 jobs (skills coverage, stipend, location).',
    "job_details": 'args {"job_id": str}. Responsibilities, requirements, stipend and location of ONE job. Use for questions about job requirements.',
}
NO_TOOL = "none"
JOB_TOOLS = {"explain_match", "skill_gap", "interview_prep", "tailor_application", "job_details"}
LIST_TOOLS = {"search_internships", "recommend_internships", "compare_jobs"}
DEFAULT_K, MAX_K = 5, 8


def _norm_id(x) -> str:
    return str(x).strip().upper()


def validate_tool_call(name: str, args: dict, session: Session) -> tuple[list[str], dict]:
    """Return (problems, resolved_args). Missing job_id falls back to the selected job."""
    problems: list[str] = []
    args = dict(args or {})
    if name == NO_TOOL:
        return problems, {}
    if name not in TOOL_SPECS:
        return [f"unknown tool '{name}'; use one of: {', '.join(TOOL_SPECS)} or '{NO_TOOL}'"], {}

    out: dict = {}
    if name in JOB_TOOLS:
        job_id = args.get("job_id") or session.selected_job_id
        if not job_id:
            problems.append("no job is selected and no job_id was given; use tool 'none' and ask the student "
                            "which job they mean, or pick a job_id from the last list shown")
        elif _norm_id(job_id) not in session.jobs:
            problems.append(f"job_id '{job_id}' does not exist in the knowledge base")
        else:
            out["job_id"] = _norm_id(job_id)
    elif name == "compare_jobs":
        ids = args.get("job_ids")
        if not isinstance(ids, list) or not 2 <= len(ids) <= 3:
            problems.append("job_ids must be a list of 2 or 3 job ids")
        else:
            norm = [_norm_id(i) for i in ids]
            bad = [i for i in norm if i not in session.jobs]
            if bad:
                problems.append(f"job_ids {bad} do not exist in the knowledge base")
            if len(set(norm)) != len(norm):
                problems.append("job_ids must be different jobs")
            if not bad and len(set(norm)) == len(norm):
                out["job_ids"] = norm
    elif name == "search_internships":
        q = args.get("query")
        if not isinstance(q, str) or not q.strip() or len(q) > 200:
            problems.append("query must be a non-empty string of at most 200 characters")
        else:
            out["query"] = q.strip()

    if name in ("search_internships", "recommend_internships"):
        try:
            k = int(args.get("k", DEFAULT_K))
        except (TypeError, ValueError):
            k = -1
        if not 1 <= k <= MAX_K:
            problems.append(f"k must be an integer from 1 to {MAX_K}")
        else:
            out["k"] = k
    return problems, out


def _brief(job: dict) -> dict:
    return {key: job.get(key) for key in ("job_id", "title", "company", "location", "domain", "duration", "stipend")}


def _coverage_row(session: Session, job: dict) -> dict:
    b = baseline_gap(session.profile, job)
    return {**_brief(job), "required_coverage": b.required_coverage, "preferred_coverage": b.preferred_coverage,
            "missing_required": b.missing_required, "missing_preferred": b.missing_preferred}


def run_tool(name: str, args: dict, session: Session) -> dict:
    """Run a validated tool call. Returns {"tool", "data"}; updates the session memory."""
    p = session.profile
    if name == "recommend_internships":
        jobs = retrieve_for_profile(p, k=max(args["k"], DEFAULT_K))
        rows = [{**_coverage_row(session, j), "retrieval_score": j.get("retrieval_score")} for j in jobs]
        rows.sort(key=lambda r: (-(r["required_coverage"] or 0), -(r["retrieval_score"] or 0)))
        rows = rows[:args["k"]]
        session.last_job_ids = [r["job_id"] for r in rows]
        data = {"how": "retrieval from the knowledge base, ranked by required-skill coverage (rule-based, no AI score)",
                "internships": rows}
    elif name == "search_internships":
        hits = search_jobs(args["query"], k=args["k"])
        rows = []
        for h in hits:
            j = session.jobs[h["job_id"]]
            rows.append({**_brief(j), "required_skills": j.get("required_skills", [])[:6], "search_score": h.get("score")})
        session.last_job_ids = [r["job_id"] for r in rows]
        data = {"query": args["query"], "internships": rows}
    elif name == "compare_jobs":
        rows = [_coverage_row(session, session.jobs[i]) for i in args["job_ids"]]
        session.last_job_ids = list(args["job_ids"])
        data = {"comparison": rows}
    else:
        job = session.jobs[args["job_id"]]
        session.selected_job_id = args["job_id"]
        if name == "job_details":
            data = {**_brief(job), **{k: job.get(k) for k in (
                "description", "responsibilities", "required_skills", "preferred_skills", "qualifications",
                "experience_required", "education_required")}}
        elif name == "explain_match":
            data = {"job": _brief(job), "match": score_job(p, job).model_dump()}
        elif name == "skill_gap":
            run = analyze_gap(p, job)
            data = {"job": _brief(job), "required_coverage": run.baseline.required_coverage,
                    "gaps": [g.model_dump() for g in sorted(run.analysis.gaps, key=lambda x: x.priority)],
                    "summary": run.analysis.summary, "partly_demonstrated": partially_demonstrated(p, job),
                    "experience": experience_check(p, job).status}
        elif name == "interview_prep":
            data = {"job": _brief(job), **prepare_interview(p, job).prep.model_dump()}
        else:  # tailor_application
            run = tailor_application(p, job)
            data = {"job": _brief(job), "resume_text": run.resume_text, "cover_letter": run.app.cover_letter}
    return {"tool": name, "data": data}


def compact_for_llm(result: dict) -> dict:
    """What the final-answer step sees: long texts are replaced by a note (the UI shows them as they are)."""
    data = dict(result["data"])
    if result["tool"] == "tailor_application":
        data = {"job": data["job"], "note": "A tailored resume and a cover letter were generated and are shown "
                "to the student separately; do not rewrite them.",
                "cover_letter_words": len(data["cover_letter"].split())}
    elif result["tool"] == "interview_prep":
        data = {"job": data["job"], "note": "Interview questions and a revision plan were generated and are "
                "shown to the student separately; summarise in one or two sentences.",
                "n_questions": len(data["questions"]),
                "revise_topics": [t["topic"] for t in data["revise_topics"]], "strategy": data["strategy"]}
    return {"tool": result["tool"], "data": data}