"""Education/qualification check evaluation on the frozen 15-case set.

Metrics were fixed BEFORE looking at any results:
1. First-attempt violation rate: share of LLM-called cases whose first answer failed
   the code validator (before any retry).
2. Final valid rate and average attempts.
3. Verdict counts (met / partly_shown / not_shown), education and qualification
   separately. This is a distribution, NOT an accuracy measure.
4. Verdict correctness is NOT measured by code. The validator only guarantees that
   each requirement is real text from the posting and that the evidence is text from
   the profile. For a manual spot-check, 5 requirement checks are drawn with
   random.Random(42) from all checks sorted by (case key, position); Sunita marks
   each as yes / partly / no. Five checks is a very small sample.

Resume-safe: results are saved after every case; cases that failed only because of
LLM/infrastructure errors stay incomplete and are retried on the next run. Metrics
and the manual sample are produced only when all 15 cases are complete.
"""
import csv
import json
import random
import time
from collections import Counter
from pathlib import Path

from src.llm import LLMError
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.qualification_agent import QualificationError, check_qualifications

PROFILES_PATH = Path("data/eval/profiles.json")
EVAL_SET_PATH = Path("data/eval/skill_gap_eval_set.json")
OUT_PATH = Path("data/eval/qualification_results.json")
MANUAL_CSV = Path("data/eval/qualification_manual_rating.csv")
PACE_SECONDS = 15  # stay under ~5 requests per minute
MAX_RETRIES = 3    # same default as check_qualifications()
COMPLETE = ("ok", "invalid_after_retries")
SEED, MANUAL_SIZE = 42, 5


def load_results() -> dict:
    if OUT_PATH.exists():
        return json.loads(OUT_PATH.read_text(encoding="utf-8"))
    return {}


def save_results(results: dict) -> None:
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def run_cases(cases, profiles, jobs, results) -> None:
    for i, (pid, jid) in enumerate(cases, 1):
        key = f"{pid}|{jid}"
        if results.get(key, {}).get("status") in COMPLETE:
            print(f"[{i}/{len(cases)}] {key}: already done, skipping")
            continue
        print(f"[{i}/{len(cases)}] {key} ...", flush=True)
        base = {"pid": pid, "job_id": jid}
        call_made = True
        try:
            run = check_qualifications(profiles[pid], jobs[jid])
            call_made = run.attempts > 0
            rec = {**base, "status": "ok", "attempts": run.attempts,
                   "first_attempt_failed": bool(run.first_attempt_problems),
                   "first_attempt_problems": run.first_attempt_problems,
                   "result": run.result.model_dump()}
            print(f"    ok | attempts={run.attempts} first-attempt problems={len(run.first_attempt_problems)}")
        except QualificationError as e:
            rec = {**base, "status": "invalid_after_retries", "attempts": MAX_RETRIES,
                   "first_attempt_failed": True, "final_problems": e.problems}
            print(f"    INVALID after {MAX_RETRIES} attempts: {e.problems}")
        except LLMError as e:
            rec = {**base, "status": "error", "category": e.category, "error": str(e)[:300]}
            print(f"    LLM ERROR ({e.category}): {str(e)[:200]}")
        results[key] = rec
        save_results(results)
        if rec["status"] == "error" and rec["category"] == "daily_quota":
            print("\nDaily quota looks exhausted on both models. Stopping; rerun later to resume.")
            return
        if call_made and i < len(cases):
            time.sleep(PACE_SECONDS)


def export_manual_sample(ok_recs, profiles) -> None:
    pool = []
    for r in sorted(ok_recs, key=lambda x: f"{x['pid']}|{x['job_id']}"):
        for idx, c in enumerate(r["result"]["checks"]):
            pool.append((f"{r['pid']}|{r['job_id']}", idx, r["pid"], c))
    picks = random.Random(SEED).sample(pool, min(MANUAL_SIZE, len(pool)))
    with MANUAL_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_key", "kind", "requirement", "profile_education", "profile_skills",
                    "verdict", "evidence", "llm_note", "verdict_correct (yes/partly/no)", "my_comment"])
        for key, _, pid, c in picks:
            p = profiles[pid]
            w.writerow([key, c["kind"], c["requirement"],
                        "; ".join(e.degree for e in p.education),
                        ", ".join(p.skills.technical),
                        c["verdict"], c["evidence"] or "", c["note"], "", ""])
    print(f"\nManual spot-check sample ({len(picks)} checks) saved: {MANUAL_CSV}")


def summarise(cases, profiles, results) -> None:
    keys = [f"{p}|{j}" for p, j in cases]
    incomplete = [k for k in keys if results.get(k, {}).get("status") not in COMPLETE]
    if incomplete:
        print(f"\nINCOMPLETE: {len(incomplete)} of {len(keys)} cases not finished: {incomplete}")
        print("Metrics NOT computed. Rerun the same command to resume.")
        return

    recs = [results[k] for k in keys]
    llm_recs = [r for r in recs if r["attempts"] > 0]
    ok_recs = [r for r in recs if r["status"] == "ok" and r["attempts"] > 0]
    first_fail = sum(r["first_attempt_failed"] for r in llm_recs)

    print(f"\n=== Education/qualification check results ({len(recs)} cases) ===")
    print(f"Cases where the LLM was called : {len(llm_recs)} (skipped: {len(recs) - len(llm_recs)})")
    print(f"First-attempt violation rate   : {first_fail}/{len(llm_recs)}")
    print(f"Final valid after retries      : {len(ok_recs)}/{len(llm_recs)}")
    print(f"Average attempts (LLM cases)   : {sum(r['attempts'] for r in llm_recs) / len(llm_recs):.2f}")

    shown = [(r["pid"], r["job_id"], r.get("first_attempt_problems") or r.get("final_problems"))
             for r in llm_recs if r["first_attempt_failed"]]
    if shown:
        print("\nFirst-attempt problems:")
        for pid, jid, probs in shown:
            print(f"  {pid} {jid}: {probs}")

    counts = Counter((c["kind"], c["verdict"]) for r in ok_recs for c in r["result"]["checks"])
    print("\nVerdict counts (a distribution, not accuracy; 'not_shown' means the profile does not "
          "show it, not that the student lacks it):")
    for kind in ("education", "qualification"):
        total = sum(n for (k, _), n in counts.items() if k == kind)
        print(f"  {kind:13s}: met={counts[(kind, 'met')]} partly_shown={counts[(kind, 'partly_shown')]} "
              f"not_shown={counts[(kind, 'not_shown')]} (total {total})")

    export_manual_sample(ok_recs, profiles)
    print(f"\nSaved: {OUT_PATH}")


def main() -> None:
    profiles = {p["id"]: CandidateProfile(**p["profile"])
                for p in json.loads(PROFILES_PATH.read_text(encoding="utf-8"))}
    eval_set = json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))
    jobs = load_jobs()
    cases = [(pid, jid) for pid, ids in eval_set.items() for jid in ids]
    results = load_results()
    run_cases(cases, profiles, jobs, results)
    summarise(cases, profiles, results)


if __name__ == "__main__":
    main()