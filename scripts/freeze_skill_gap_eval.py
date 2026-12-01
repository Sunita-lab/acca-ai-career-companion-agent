import json
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.baseline import baseline_gap

RANKS = (0, 4, 9)  # rank 1, 5 and 10 in the saved M2 ranking
OUT_PATH = Path("data/eval/skill_gap_eval_set.json")

profiles = {
    p["id"]: CandidateProfile(**p["profile"])
    for p in json.loads(Path("data/eval/profiles.json").read_text(encoding="utf-8"))
}
matching = json.loads(Path("data/eval/matching_results.json").read_text(encoding="utf-8"))
jobs = load_jobs()

eval_set = {}
for pid, data in matching.items():
    ranked = sorted(data["all_scored"], key=lambda x: (-x["score"], x["job_id"]))
    picks = [ranked[i] for i in RANKS if i < len(ranked)]
    eval_set[pid] = [item["job_id"] for item in picks]
    print(f"{pid}: {len(ranked)} scored jobs in M2 results")
    for item in picks:
        gap = baseline_gap(profiles[pid], jobs[item["job_id"]])
        print(f"   {item['job_id']} score={item['score']} | "
              f"missing required={len(gap.missing_required)} "
              f"missing preferred={len(gap.missing_preferred)} | {gap.title}")

OUT_PATH.write_text(json.dumps(eval_set, indent=2), encoding="utf-8")
print(f"\nSaved: {OUT_PATH}")