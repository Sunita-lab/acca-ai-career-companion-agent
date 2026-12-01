"""Skill Gap evaluation: rule-based baseline vs LLM agent on the frozen 15-case set.

Metrics were fixed BEFORE looking at any results:
1. First-attempt violation rate: share of LLM-called cases whose first answer failed
   the code validator (before any retry).
2. Final valid rate and average attempts.
3. Delivery: baseline gives only a missing-skill list; the agent also gives learning
   steps and a project idea per gap (enforced by the schema, so not a quality finding).
4. Project reuse: cases where more than 2 project ideas build on the same existing
   project (a rule from the prompt).
Quality of the advice is NOT measured here (LLM judge + manual check, separate step).

The script is resume-safe: results are saved after every case. Cases that failed only
because of LLM/infrastructure errors stay incomplete and are retried on the next run.
Metrics are computed only when all cases are complete.
"""
import json
import time
from pathlib import Path

from src.llm import LLMError
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.agent import GapAnalysisError, analyze_gap

PROFILES_PATH = Path("data/eval/profiles.json")
EVAL_SET_PATH = Path("data/eval/skill_gap_eval_set.json")
OUT_PATH = Path("data/eval/skill_gap_results.json")
PACE_SECONDS = 15  # stay under ~5 requests per minute
MAX_RETRIES = 3    # same default as analyze_gap()
COMPLETE = ("ok", "invalid_after_retries")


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
            run = analyze_gap(profiles[pid], jobs[jid])
            call_made = run.attempts > 0
            rec = {**base, "status": "ok", "attempts": run.attempts,
                   "first_attempt_failed": bool(run.first_attempt_problems),
                   "first_attempt_problems": run.first_attempt_problems,
                   "baseline": run.baseline.model_dump(),
                   "analysis": run.analysis.model_dump()}
            print(f"    ok | attempts={run.attempts} first-attempt problems={len(run.first_attempt_problems)}")
        except GapAnalysisError as e:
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


def summarise(cases, profiles, results) -> None:
    keys = [f"{p}|{j}" for p, j in cases]
    incomplete = [k for k in keys if results.get(k, {}).get("status") not in COMPLETE]
    if incomplete:
        print(f"\nINCOMPLETE: {len(incomplete)} of {len(keys)} cases not finished: {incomplete}")
        print("Metrics NOT computed. Rerun the same command to resume.")
        return

    recs = [results[k] for k in keys]
    llm_recs = [r for r in recs if r["attempts"] > 0]
    ok_recs = [r for r in recs if r["status"] == "ok"]
    first_fail = sum(r["first_attempt_failed"] for r in llm_recs)

    print(f"\n=== Skill Gap results ({len(recs)} cases) ===")
    print(f"Cases where the LLM was called : {len(llm_recs)} (no-gap cases skipped: {len(recs) - len(llm_recs)})")
    print(f"First-attempt violation rate   : {first_fail}/{len(llm_recs)}")
    print(f"Final valid after retries      : {sum(r['status'] == 'ok' for r in llm_recs)}/{len(llm_recs)}")
    print(f"Average attempts (LLM cases)   : {sum(r['attempts'] for r in llm_recs) / len(llm_recs):.2f}")

    shown = [(r["pid"], r["job_id"], r.get("first_attempt_problems") or r.get("final_problems"))
             for r in llm_recs if r["first_attempt_failed"]]
    if shown:
        print("\nFirst-attempt problems:")
        for pid, jid, probs in shown:
            print(f"  {pid} {jid}: {probs}")

    total_gaps = sum(len(r["baseline"]["missing_required"]) + len(r["baseline"]["missing_preferred"])
                     for r in ok_recs)
    agent_gaps = sum(len(r["analysis"]["gaps"]) for r in ok_recs)
    print(f"\nDelivery over {len(ok_recs)} valid cases: baseline lists {total_gaps} missing skills "
          f"(0 learning steps, 0 project ideas); agent gives {agent_gaps} gaps, each with "
          f"learning steps and a project idea (enforced by the schema).")

    flagged, standalone, ideas_total = [], 0, 0
    for r in ok_recs:
        titles = [p.title.lower() for p in profiles[r["pid"]].projects]
        counts = {t: 0 for t in titles}
        for g in r["analysis"]["gaps"]:
            ideas_total += 1
            hit = [t for t in titles if t in g["project_idea"].lower()]
            standalone += not hit
            for t in hit:
                counts[t] += 1
        if any(c > 2 for c in counts.values()):
            flagged.append((r["pid"], r["job_id"], {t: c for t, c in counts.items() if c > 2}))
    print(f"\nProject reuse (rule: at most 2 ideas per existing project): "
          f"{len(flagged)}/{len(ok_recs)} cases broke it")
    for f in flagged:
        print("  ", f)
    print(f"Ideas that mention no existing project title: {standalone}/{ideas_total}")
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