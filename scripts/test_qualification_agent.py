import json

import src.skill_gap.qualification_agent as qa
from src.profile.schema import CandidateProfile, Education, Project, Skills

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "SQL"]),
    projects=[Project(title="Sales Dashboard", technologies=["Tableau"])],
)
EDU = "B.Tech CS/IT or related"
Q1 = "Familiarity with relational databases."
job = {"job_id": "JOB-T", "education_required": EDU, "qualifications": [Q1]}
job_none = {"job_id": "JOB-N", "education_required": None, "qualifications": []}


def check(req, kind, verdict, evidence):
    return {"requirement": req, "kind": kind, "verdict": verdict,
            "evidence": evidence, "note": "Short explanation of the verdict."}


def payload(checks):
    return json.dumps({"job_id": "JOB-T", "checks": checks})


BASE = [check(EDU, "education", "met", "B.Tech CSE"),
        check(Q1, "qualification", "met", "SQL")]
GOOD = payload(BASE)
INVENTED = payload(BASE + [check("Knows Kubernetes well", "qualification", "not_shown", None)])
BROKEN = "this is not json"


def run(name, replies, calls, attempts=None, first_kw=None, error=False,
        retry_kw=None, use_job=job):
    prompts = []

    def fake(prompt, system=None, json_mode=False, temperature=0.0):
        prompts.append(prompt)
        return replies[min(len(prompts) - 1, len(replies) - 1)]

    qa.ask_llm = fake
    try:
        result, failed = qa.check_qualifications(profile, use_job), False
    except qa.QualificationError:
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
          + (f" attempts={result.attempts}" if result else " (raised QualificationError)" if failed else ""))


run("valid on first try", [GOOD], calls=1, attempts=1)
run("invented requirement, then valid", [INVENTED, GOOD], calls=2, attempts=2,
    first_kw="not a requirement", retry_kw="not a requirement")
run("broken JSON, then valid", [BROKEN, GOOD], calls=2, attempts=2,
    first_kw="not valid JSON", retry_kw="not valid JSON")
run("always invalid -> error after 3 tries", [INVENTED], calls=3, error=True,
    retry_kw="not a requirement")
run("no requirements -> no LLM call", [GOOD], calls=0, attempts=0, use_job=job_none)