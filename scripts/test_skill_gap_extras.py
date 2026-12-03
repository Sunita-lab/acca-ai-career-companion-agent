import json
from collections import Counter
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.extras import experience_check, min_years_required, partially_demonstrated

# (text, expected minimum years)
cases = [("Fresher", 0.0), ("0-1 years", 0.0), ("1-2 years", 1.0), ("2+ years", 2.0),
         ("6 months", 0.5), (None, None), ("Not specified", None)]
print("--- min_years_required checks")
for text, expected in cases:
    got = min_years_required(text)
    print(f"{'OK  ' if got == expected else 'FAIL'} {text!r}: expected={expected} got={got}")

jobs = load_jobs()
print("\n--- experience_required values in all", len(jobs), "jobs")
for value, n in Counter(j.get("experience_required") for j in jobs.values()).most_common():
    print(f"  {n:3d} x {value!r} -> min_years={min_years_required(value)}")

profiles = {
    p["id"]: CandidateProfile(**p["profile"])
    for p in json.loads(Path("data/eval/profiles.json").read_text(encoding="utf-8"))
}
eval_set = json.loads(Path("data/eval/skill_gap_eval_set.json").read_text(encoding="utf-8"))
print("\n--- on the 15 frozen cases")
for pid, ids in eval_set.items():
    for jid in ids:
        e = experience_check(profiles[pid], jobs[jid])
        print(pid, jid, "| partial:", partially_demonstrated(profiles[pid], jobs[jid]),
              "| experience:", e.status)