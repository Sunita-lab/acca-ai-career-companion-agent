import json
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.qualification import expected_requirements
from src.skill_gap.qualification_agent import check_qualifications

profiles = {
    p["id"]: CandidateProfile(**p["profile"])
    for p in json.loads(Path("data/eval/profiles.json").read_text(encoding="utf-8"))
}
jobs = load_jobs()

pid, job_id = "P5_uiux", "JOB-140"
profile, job = profiles[pid], jobs[job_id]

print(f"{pid} | {job_id} {job['title']}")
print("education:", [(e.degree, e.year) for e in profile.education])
print("projects :", [(p.title, p.technologies) for p in profile.projects])
print("requirements:")
for kind, text in expected_requirements(job):
    print(f"  [{kind}] {text}")

run = check_qualifications(profile, job)
print("\nLLM calls:", run.attempts)
print("first-attempt problems:", run.first_attempt_problems)
print()
print(run.result.model_dump_json(indent=2))
