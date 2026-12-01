import json
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.baseline import baseline_gap
from src.skill_gap.normalize import same_skill

# (a, b, lenient, expected)
pairs = [
    ("React", "React.js", True, True),
    ("React", "React.js", False, False),
    ("Scikit-Learn", "scikit-learn", False, True),
    ("Power BI", "PowerBI", False, True),
    ("C", "C++", True, False),
    ("C#", "C++", True, False),
    ("C++", "c++", False, True),
    ("Java", "JavaScript", True, False),
]
print("--- normalisation checks")
for a, b, lenient, expected in pairs:
    got = same_skill(a, b, lenient)
    print(f"{'OK  ' if got == expected else 'FAIL'} {a!r} vs {b!r} lenient={lenient}: expected={expected} got={got}")

print("\n--- baseline on saved M2 data (no API calls)")
profiles = {
    p["id"]: CandidateProfile(**p["profile"])
    for p in json.loads(Path("data/eval/profiles.json").read_text(encoding="utf-8"))
}
matching = json.loads(Path("data/eval/matching_results.json").read_text(encoding="utf-8"))
jobs = load_jobs()
for pid, data in matching.items():
    top = max(data["all_scored"], key=lambda x: x.get("score", 0))
    gap = baseline_gap(profiles[pid], jobs[top["job_id"]])
    print(f"{pid} | {gap.job_id} {gap.title}")
    print(f"   required coverage={gap.required_coverage} preferred coverage={gap.preferred_coverage}")
    print(f"   missing required : {gap.missing_required}")
    print(f"   missing preferred: {gap.missing_preferred}")