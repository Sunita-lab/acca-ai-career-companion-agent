import json
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.resume.agent import tailor_application

profiles = {
    p["id"]: CandidateProfile(**p["profile"])
    for p in json.loads(Path("data/eval/profiles.json").read_text(encoding="utf-8"))
}
eval_set = json.loads(Path("data/eval/skill_gap_eval_set.json").read_text(encoding="utf-8"))
jobs = load_jobs()

pid = "P1_ml"
job_id = eval_set[pid][2]  # JOB-010
profile, job = profiles[pid], jobs[job_id]

print(f"{pid} | {job_id} {job['title']} | {job['company']}")
print("projects:", [(p.title, p.description, p.technologies) for p in profile.projects])

run = tailor_application(profile, job)

print("\nLLM calls:", run.attempts)
print("first-attempt problems:", run.first_attempt_problems)
print("keywords_used:", run.app.keywords_used)
print("\n===== RESUME =====")
print(run.resume_text)
print("\n===== COVER LETTER =====")
print(run.app.cover_letter)
print("\nwords in letter:", len(run.app.cover_letter.split()))