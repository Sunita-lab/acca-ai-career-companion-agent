import json

import src.assistant.router as router
from src.assistant.session import Session
from src.profile.schema import CandidateProfile, Education, Project, Skills

profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python", "PyTorch"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python", "PyTorch"])],
)


def mk(job_id, title):
    return {"job_id": job_id, "title": title, "company": "Acme", "required_skills": ["Python"]}


JOBS = {"JOB-001": mk("JOB-001", "ML Intern"), "JOB-002": mk("JOB-002", "MLOps Intern")}


def session(selected=None, last=()):
    s = Session(profile=profile, jobs=JOBS)
    s.selected_job_id = selected
    s.last_job_ids = list(last)
    return s


def reply(tool, args=None, reason="Because the student asked."):
    return json.dumps({"tool": tool, "args": args or {}, "reason": reason})


def run(name, replies, calls, tool=None, args=None, first_kw=None, error=False, retry_kw=None,
        sess=None, message="Tell me about it", tool_results=None):
    prompts = []

    def fake(prompt, system=None, json_mode=False, temperature=0.0):
        prompts.append(prompt)
        return replies[min(len(prompts) - 1, len(replies) - 1)]

    router.ask_llm = fake
    try:
        d, failed = router.route(message, sess or session(), tool_results=tool_results), False
    except router.RouterError:
        d, failed = None, True
    ok = failed == error and len(prompts) == calls
    if d is not None:
        ok = ok and d.tool == tool and d.args == (args if args is not None else d.args)
        if first_kw is None:
            ok = ok and d.first_attempt_problems == []
        else:
            ok = ok and any(first_kw in p for p in d.first_attempt_problems)
    if retry_kw is not None:
        ok = ok and len(prompts) > 1 and retry_kw in prompts[1]
    print(f"{'OK  ' if ok else 'FAIL'} {name}: llm_calls={len(prompts)}"
          + (f" tool={d.tool} args={d.args}" if d else " (raised RouterError)" if failed else ""))
    return prompts


p = run("valid on first try", [reply("job_details", {"job_id": "job-001"})], 1,
        tool="job_details", args={"job_id": "JOB-001"})
p = run("prompt shows tools, memory and the message",
        [reply("none")], 1, tool="none", args={},
        sess=session(selected="JOB-002", last=["JOB-001", "JOB-002"]), message="What about the second one?")[0]
for name, ok in {
    "prompt lists the tools": "- skill_gap:" in p and "- none: no tool needed" in p,
    "prompt shows the selected job": "Selected job: JOB-002 (MLOps Intern at Acme)" in p,
    "prompt numbers the last list": "1. JOB-001" in p and "2. JOB-002" in p,
    "prompt contains the latest message": "What about the second one?" in p,
}.items():
    print(f"{'OK  ' if ok else 'FAIL'} {name}")

run("job id falls back to the selected job", [reply("skill_gap")], 1, tool="skill_gap",
    args={"job_id": "JOB-002"}, sess=session(selected="JOB-002"))
run("unknown tool, then valid", [reply("book_flight"), reply("none")], 2, tool="none", args={},
    first_kw="unknown tool", retry_kw="unknown tool")
run("job tool without any job, then none", [reply("skill_gap"), reply("none")], 2, tool="none", args={},
    first_kw="no job is selected", retry_kw="no job is selected")
run("invented job id, then valid", [reply("job_details", {"job_id": "JOB-999"}), reply("job_details", {"job_id": "JOB-001"})],
    2, tool="job_details", args={"job_id": "JOB-001"}, first_kw="does not exist", retry_kw="does not exist")
run("broken JSON, then valid", ["not json", reply("none")], 2, tool="none", args={},
    first_kw="not valid JSON", retry_kw="not valid JSON")
run("JSON that is not an object, then valid", ["[1, 2]", reply("none")], 2, tool="none", args={},
    first_kw="not valid JSON")
run("always invalid -> RouterError after 3 tries", [reply("book_flight")], 3, error=True, retry_kw="unknown tool")
p = run("tool results of this turn appear in the prompt", [reply("none")], 1, tool="none", args={},
        tool_results=[{"tool": "job_details", "data": {"job_id": "JOB-001", "title": "ML Intern"}}])[0]
print(f"{'OK  ' if 'ML Intern' in p and 'TOOL RESULTS ALREADY OBTAINED' in p else 'FAIL'} tool results are inserted")