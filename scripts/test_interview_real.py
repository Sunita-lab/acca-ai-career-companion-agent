import json
from pathlib import Path

from src.interview.agent import prepare_interview
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile

profiles = {
    p["id"]: CandidateProfile(**p["profile"])
    for p in json.loads(Path("data/eval/profiles.json").read_text(encoding="utf-8"))
}
eval_set = json.loads(Path("data/eval/skill_gap_eval_set.json").read_text(encoding="utf-8"))
jobs = load_jobs()

pid = "P1_ml"
job_id = eval_set[pid][2]  # JOB-010, rank 10 in the saved M2 ranking
profile, job = profiles[pid], jobs[job_id]

print(f"{pid} | {job_id} {job['title']}")
print("projects:", [(p.title, p.description) for p in profile.projects])

run = prepare_interview(profile, job)

print("\nbaseline missing required :", run.baseline.missing_required)
print("baseline missing preferred:", run.baseline.missing_preferred)
print("LLM calls:", run.attempts)
print("first-attempt problems:", run.first_attempt_problems)

print("\nQUESTIONS")
for n, q in enumerate(run.prep.questions, 1):
    print(f"{n:2d}. [{q.type} | {q.difficulty}] {q.question}")
    print(f"      based_on: {q.based_on}")
    print(f"      tip: {q.prep_tip}")

print("\nREVISE TOPICS")
for t in run.prep.revise_topics:
    print(f"- {t.topic} ({t.reason}): {t.why}")

print("\nSTRATEGY:", run.prep.strategy)