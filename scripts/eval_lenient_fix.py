"""Experiment (Milestone 4.3): the lenient skill-name rule of the Skill Gap baseline.

Run: python -m scripts.eval_lenient_fix        (no AI calls; reads data/eval/profiles.json, data/eval/heldout_profiles.json and the postings)

PROBLEM (known since M3): src/skill_gap/normalize.py treats two skill names as the same when all words of
ONE name are inside the other, in either direction. A student with "PyTorch" is therefore counted as having a
job's "PyTorch Geometric", which hides a real gap.

RULES COMPARED (a decision is "does the student have this job skill?")
  R0  current rule: all words of one name are inside the other (either direction)
  R1  one direction: all words of the JOB skill are inside a student skill. Fixed before the first run.
      First run (5 frozen profiles x 171 postings, 5905 decisions): 58 decisions changed from "has" to
      "missing"; read one by one, 20 were right, 32 wrong and 6 unclear. R1 turned out to be worse than R0
      on these changes, mostly for "Basic Python", "Go or Python", "HTML5/CSS3" and similar names.
      (A variant R2 that also ignores the word "js" gave exactly the same changes and was dropped.)
  R3  designed AFTER reading those 58 changes, so its numbers on the 5 frozen profiles are optimistic:
        - the words basic, basics, fundamentals, knowledge, js and microsoft are ignored on both sides
        - "X or Y": one alternative is enough
        - "A/B", "A and B", "A & B": every part must be covered (each by any student skill)
        - otherwise as R1 (all words of the job skill inside one student skill)
Data: (1) the 5 frozen profiles of data/eval/profiles.json (the design data); (2) HELD-OUT: the resumes 06 to 10,
parsed by scripts/build_heldout_profiles.py into data/eval/heldout_profiles.json, without any profile whose name
is one of the 5 frozen profiles (not used to design R3). (3) The 15 frozen skill gap cases of
data/eval/skill_gap_eval_set.json: the number of missing skills according to the rule-based check, R0 vs R3.
The student's skills are the listed technical skills plus project technologies, as baseline_gap does; every
required and preferred skill of the 171 postings is one decision.
REPORTED: decisions that change from "has" to "missing" under R1 and R3, pairs affected, every distinct changed
decision (job skill vs the student skills that matched under R0), and the effect on required-skill coverage.
Whether a change is right is judged by reading the list (the author and an AI assistant); there is no
ground truth. After R3 is applied to normalize.has_skill, the last line confirms that the module gives the
R3 answer in all decisions.
Limits: 5 frozen + a few held-out synthetic profiles, synthetic postings, skill names standardised to the
dataset naming; a handful of changes is read by two people, so a rule that looks right here is not proven.
"""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.baseline import student_skills
from src.skill_gap.normalize import has_skill, same_skill, strict_key, tokens

PROFILES_PATH = Path("data/eval/profiles.json")
QUALIFIERS = {"js", "basic", "basics", "fundamentals", "knowledge", "microsoft"}


def covered_r0(job_skill: str, pool: list[str]) -> bool:
    return any(same_skill(job_skill, s, True) for s in pool)


def covered_r1(job_skill: str, pool: list[str]) -> bool:
    tj = tokens(job_skill)
    return any(strict_key(job_skill) == strict_key(s) or (tj and tj <= tokens(s)) for s in pool)


def _words(skill: str) -> frozenset:
    return tokens(skill) - QUALIFIERS


def _one_direction(skill: str, pool: list[str]) -> bool:
    tj = _words(skill)
    return bool(tj) and any(strict_key(skill) == strict_key(s) or tj <= _words(s) for s in pool)


def covered_r3(job_skill: str, pool: list[str]) -> bool:
    if _one_direction(job_skill, pool):
        return True
    alternatives = re.split(r"\s+or\s+", job_skill, flags=re.IGNORECASE)
    for alt in alternatives:
        parts = [p.strip() for p in re.split(r"\s*/\s*|\s+and\s+|\s*&\s*", alt, flags=re.IGNORECASE) if p.strip()]
        if (len(parts) > 1 or len(alternatives) > 1) and all(_one_direction(p, pool) for p in parts):
            return True
    return False


RULES = {"R0": covered_r0, "R1": covered_r1, "R3": covered_r3}


def coverage(job: dict, pool: list[str], rule) -> float | None:
    req = job.get("required_skills", [])
    return sum(rule(s, pool) for s in req) / len(req) if req else None


def load_heldout(frozen_names: set[str]) -> dict[str, CandidateProfile]:
    """Profiles of data/eval/heldout_profiles.json (made by scripts/build_heldout_profiles.py) that are not frozen."""
    path = Path("data/eval/heldout_profiles.json")
    if not path.exists():
        print("  (data/eval/heldout_profiles.json not found: run scripts.build_heldout_profiles first)")
        return {}
    out = {}
    for name, data in json.loads(path.read_text(encoding="utf-8")).items():
        profile = CandidateProfile(**data)
        if profile.name in frozen_names:
            print(f"  ({name} is a frozen profile, left out)")
        else:
            out[name] = profile
    return out


def skill_gap_set(profiles: dict[str, CandidateProfile], jobs: dict) -> None:
    """Effect on the 15 frozen skill gap cases (offline, only the rule-based part)."""
    path = Path("data/eval/skill_gap_eval_set.json")
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    candidates = [data] if isinstance(data, list) else [v for v in data.values() if isinstance(v, list)]
    cases = next((c for c in candidates if c and all(isinstance(x, dict) for x in c)), [])
    totals = {"R0": [0, 0], "R3": [0, 0]}
    used = 0
    for c in cases:
        pid = c.get("profile_id") or c.get("profile")
        jid = c.get("job_id") or (c.get("job") or {}).get("job_id")
        if pid not in profiles or jid not in jobs:
            continue
        used += 1
        pool = student_skills(profiles[pid])
        for name, rule in (("R0", covered_r0), ("R3", covered_r3)):
            totals[name][0] += sum(not rule(s, pool) for s in jobs[jid].get("required_skills", []))
            totals[name][1] += sum(not rule(s, pool) for s in jobs[jid].get("preferred_skills", []))
    if not used:
        shape = {k: type(v).__name__ for k, v in data.items()} if isinstance(data, dict) else type(data).__name__
        keys = sorted(cases[0]) if cases else "no list of cases found"
        print(f"\nSkill gap eval set: structure not recognised (top level: {shape}; case keys: {keys}); skipped")
        return
    print(f"\nFrozen skill gap cases found in the file: {used}. Missing skills according to the rule-based check:")
    for name, (req, pref) in totals.items():
        print(f"  {name}: {req + pref} missing (required {req}, preferred {pref})")


def measure(title: str, profiles: dict[str, CandidateProfile], jobs: dict) -> int:
    decisions = 0
    changed = {"R1": [], "R3": []}
    pairs = {"R1": set(), "R3": set()}
    cov = {n: [] for n in RULES}
    full = Counter()
    module_differs = 0
    for pid, profile in profiles.items():
        pool = student_skills(profile)
        for job in jobs.values():
            for kind in ("required_skills", "preferred_skills"):
                for skill in job.get(kind, []):
                    decisions += 1
                    base = covered_r0(skill, pool)
                    for name in ("R1", "R3"):
                        if base and not RULES[name](skill, pool):
                            changed[name].append((pid, skill, [s for s in pool if same_skill(skill, s, True)]))
                            pairs[name].add((pid, job["job_id"]))
                    if bool(has_skill(skill, pool, True)) != bool(covered_r3(skill, pool)):
                        module_differs += 1
            for name, rule in RULES.items():
                c = coverage(job, pool, rule)
                if c is not None:
                    cov[name].append(c)
                    full[name] += c == 1.0
    print(f"\n=== {title}: {len(profiles)} profiles x {len(jobs)} postings = {len(profiles) * len(jobs)} pairs, "
          f"{decisions} skill decisions ===")
    if not decisions:
        return 0
    for name in ("R1", "R3"):
        print(f"{name}: {len(changed[name])} decisions change from 'has' to 'missing' "
              f"({len(changed[name]) / decisions:.2%}), {len(pairs[name])} pairs affected")
    print("Mean required-skill coverage: " + " | ".join(f"{n} {sum(v) / len(v):.3f}" for n, v in cov.items()))
    print("Pairs where the student covers ALL required skills: " + " | ".join(f"{n} {full[n]}" for n in RULES))
    for name in ("R3", "R1"):
        counts = Counter((skill, tuple(via)) for _, skill, via in changed[name])
        print(f"Distinct decisions that change under {name} (job skill | student skill(s) matched under R0 | times):")
        for (skill, via), n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
            print(f"  {skill!r} | {sorted(set(via))} | {n}")
        if not counts:
            print("  none")
    return module_differs


def main() -> None:
    profiles = {p["id"]: CandidateProfile(**p["profile"])
                for p in json.loads(PROFILES_PATH.read_text(encoding="utf-8"))}
    jobs = load_jobs()
    differs = measure("DESIGN DATA (5 frozen profiles)", profiles, jobs)
    heldout = load_heldout({p.name for p in profiles.values()})
    print(f"\nHeld-out profiles found: {sorted(heldout)}")
    differs += measure("HELD-OUT DATA (not used to design R3)", heldout, jobs) if heldout else 0
    skill_gap_set(profiles, jobs)
    print(f"\nnormalize.has_skill differs from R3 in {differs} decisions "
          "(expected: many before the fix is applied, 0 after)")


if __name__ == "__main__":
    main()