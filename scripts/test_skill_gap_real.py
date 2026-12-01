import json
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.agent import analyze_gap

profiles = {
    p["id"]: CandidateProfile(**p["profile"])
    for p in json.loads(Path("data/eval/profiles.json").read_text(encoding="utf-8"))
}
eval_set = json.loads(Path("data/eval/skill_gap_eval_set.json").read_text(encoding="utf-8"))
jobs = load_jobs()

pid = "P1_ml"
job_id = eval_set[pid][2]  # rank 10 in the saved M2 ranking
run = analyze_gap(profiles[pid], jobs[job_id])

print(f"{pid} | {job_id} {run.baseline.title}")
print("baseline missing required :", run.baseline.missing_required)
print("baseline missing preferred:", run.baseline.missing_preferred)
print("LLM calls:", run.attempts)
print("first-attempt problems:", run.first_attempt_problems)
print()
print(run.analysis.model_dump_json(indent=2))