import json

import src.skill_gap.agent as agent
from src.profile.schema import CandidateProfile, Skills

profile = CandidateProfile(name="Test Student", skills=Skills(technical=["Python"]))
job = {
    "job_id": "JOB-T", "title": "Test Intern", "domain": "ML/AI",
    "description": "Train and deploy small models.",
    "responsibilities": ["Train models", "Containerise services"],
    "required_skills": ["Python", "Linear Algebra"],
    "preferred_skills": ["Docker", "CUDA"],
}
job_no_gap = {**job, "job_id": "JOB-N", "required_skills": ["Python"], "preferred_skills": []}


def gap_item(skill, importance, priority):
    return {"skill": skill, "importance": importance, "priority": priority,
            "why_it_matters": "Needed for the role's daily tasks.",
            "learning_steps": ["Read the basics", "Do 5 practice exercises"],
            "project_idea": "Build a small demo project using it."}


def payload(gaps):
    return json.dumps({"job_id": "JOB-T", "gaps": gaps,
                       "summary": "Student needs three skills for this job."})


BASE = [gap_item("Linear Algebra", "required", 1), gap_item("Docker", "preferred", 2),
        gap_item("CUDA", "preferred", 3)]
GOOD = payload(BASE)
INVENTED = payload(BASE + [gap_item("Kubernetes", "preferred", 4)])
BROKEN = "this is not json"


def run(name, replies, calls, attempts=None, first_kw=None, error=False, retry_kw=None, use_job=job):
    prompts = []

    def fake(prompt, system=None, json_mode=False, temperature=0.0):
        prompts.append(prompt)
        return replies[min(len(prompts) - 1, len(replies) - 1)]

    agent.ask_llm = fake
    try:
        result, failed = agent.analyze_gap(profile, use_job), False
    except agent.GapAnalysisError:
        result, failed = None, True

    ok = failed == error and len(prompts) == calls
    if result is not None:
        ok = ok and result.attempts == attempts
        if first_kw is None:
            ok = ok and result.first_attempt_problems == []
        else:
            ok = ok and any(first_kw in p for p in result.first_attempt_problems)
    if retry_kw is not None:
        ok = ok and len(prompts) > 1 and retry_kw in prompts[1]
    print(f"{'OK  ' if ok else 'FAIL'} {name}: llm_calls={len(prompts)}"
          + (f" attempts={result.attempts}" if result else " (raised GapAnalysisError)" if failed else ""))


run("valid on first try", [GOOD], calls=1, attempts=1)
run("invented skill, then valid", [INVENTED, GOOD], calls=2, attempts=2,
    first_kw="not a gap", retry_kw="not a gap")
run("broken JSON, then valid", [BROKEN, GOOD], calls=2, attempts=2,
    first_kw="not valid JSON", retry_kw="not valid JSON")
run("always invalid -> error after 3 tries", [INVENTED], calls=3, error=True, retry_kw="not a gap")
run("no gaps -> no LLM call", [GOOD], calls=0, attempts=0, use_job=job_no_gap)