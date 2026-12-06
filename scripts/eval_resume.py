"""Resume and cover letter evaluation: the top-ranked job of each of the 5 frozen profiles.

Metrics were fixed BEFORE looking at any results:
1. First-attempt violation rate (before any retry), final valid rate, average attempts.
   The list of first-attempt violations shows what the validator caught.
2. No fabrication rate is claimed: in final outputs it is 0 by construction (the validator
   rejects anything it detects). Only the violations caught at the first attempt are real data.
3. Skills order, baseline vs tailored (computed in code): how many of the first 3 skills
   match the job. Baseline = the order in the profile, tailored = the order written by the LLM.
4. Rough check, strength words ("strong", "extensive", "proficient", ...) in the summary and
   cover letter. The validator does not catch unsupported adjectives; the baseline resume has
   no prose, so this is a risk indicator for the agent only.
5. Quality is NOT measured by code. An AI judge (different model from the generator, but a
   single judge) rates relevance, tone and unsupported claims on all 5 cases from the
   exported file. Treat this as a small experiment.

Resume-safe: results are saved after every case; cases that failed only because of
LLM/infrastructure errors stay incomplete and are retried on the next run. Metrics are
produced only when all cases are complete.
"""
import json
import re
import time
from pathlib import Path

from src.llm import LLMError
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.resume.agent import ApplicationError, tailor_application
from src.resume.validate import is_relevant, job_skills

PROFILES_PATH = Path("data/eval/profiles.json")
EVAL_SET_PATH = Path("data/eval/skill_gap_eval_set.json")
OUT_PATH = Path("data/eval/resume_results.json")
JUDGE_MD = Path("data/eval/resume_judge_input.md")
PACE_SECONDS = 15  # stay under ~5 requests per minute
MAX_RETRIES = 3    # same default as tailor_application()
COMPLETE = ("ok", "invalid_after_retries")

STRENGTH_WORDS = ["strong", "extensive", "expert", "expertise", "proficient", "proficiency",
                  "advanced", "excellent", "exceptional", "solid",  "seasoned", "mastery"]


def load_results() -> dict:
    if OUT_PATH.exists():
        return json.loads(OUT_PATH.read_text(encoding="utf-8"))
    return {}


def save_results(results: dict) -> None:
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def strength_count(text: str) -> int:
    return sum(len(re.findall(r"\b" + w + r"\b", text.lower())) for w in STRENGTH_WORDS)


def run_cases(cases, profiles, jobs, results) -> None:
    for i, (pid, jid) in enumerate(cases, 1):
        key = f"{pid}|{jid}"
        if results.get(key, {}).get("status") in COMPLETE:
            print(f"[{i}/{len(cases)}] {key}: already done, skipping")
            continue
        print(f"[{i}/{len(cases)}] {key} ...", flush=True)
        base = {"pid": pid, "job_id": jid}
        try:
            run = tailor_application(profiles[pid], jobs[jid])
            rec = {**base, "status": "ok", "attempts": run.attempts,
                   "first_attempt_failed": bool(run.first_attempt_problems),
                   "first_attempt_problems": run.first_attempt_problems,
                   "app": run.app.model_dump(), "resume_text": run.resume_text}
            print(f"    ok | attempts={run.attempts} first-attempt problems={len(run.first_attempt_problems)}")
        except ApplicationError as e:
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
        if i < len(cases):
            time.sleep(PACE_SECONDS)


def export_judge_file(ok_recs, profiles, jobs) -> None:
    lines = ["# Resume and cover letter outputs to rate", "",
             "Rate each case 1-5 on: relevance (resume and letter fit this job and use the student's "
             "real strengths), tone (professional and natural). Also say yes/no for ungrounded_claim "
             "(anything about the student that is not supported by the profile, including adjectives "
             "such as 'strong' for a skill whose level the profile does not state).", ""]
    for n, r in enumerate(ok_recs, 1):
        p, job = profiles[r["pid"]], jobs[r["job_id"]]
        lines += [f"## Case {n} ({r['pid']}|{r['job_id']})", "",
                  f"**Student education:** {', '.join(e.degree for e in p.education)}",
                  f"**Student technical skills:** {', '.join(p.skills.technical)}",
                  "**Student projects:** " + "; ".join(
                      f"{x.title} ({', '.join(x.technologies)}; description: {x.description})" for x in p.projects),
                  "", f"**Job:** {job['title']} at {job['company']}",
                  "**Responsibilities:** " + " | ".join(job.get("responsibilities", [])),
                  f"**Required skills:** {', '.join(job['required_skills'])}",
                  f"**Preferred skills:** {', '.join(job.get('preferred_skills', []))}", "",
                  "### Tailored resume", "```", r["resume_text"], "```", "",
                  "### Cover letter", "", r["app"]["cover_letter"], ""]
    JUDGE_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved: {JUDGE_MD}")


def summarise(cases, profiles, jobs, results) -> None:
    keys = [f"{p}|{j}" for p, j in cases]
    incomplete = [k for k in keys if results.get(k, {}).get("status") not in COMPLETE]
    if incomplete:
        print(f"\nINCOMPLETE: {len(incomplete)} of {len(keys)} cases not finished: {incomplete}")
        print("Metrics NOT computed. Rerun the same command to resume.")
        return

    recs = [results[k] for k in keys]
    ok_recs = [r for r in recs if r["status"] == "ok"]
    first_fail = sum(r["first_attempt_failed"] for r in recs)
    print(f"\n=== Resume and cover letter results ({len(recs)} cases) ===")
    print(f"First-attempt violation rate : {first_fail}/{len(recs)}")
    print(f"Final valid after retries    : {len(ok_recs)}/{len(recs)}")
    print(f"Average attempts             : {sum(r['attempts'] for r in recs) / len(recs):.2f}")
    for r in recs:
        probs = r.get("first_attempt_problems") or r.get("final_problems")
        if r["first_attempt_failed"]:
            print(f"  first-attempt problems, {r['pid']} {r['job_id']}: {probs}")

    print("\nSkills order: job-matching skills among the first 3 (baseline = profile order):")
    tot_base = tot_tail = 0
    for r in ok_recs:
        p, job = profiles[r["pid"]], jobs[r["job_id"]]
        js = job_skills(job)
        base = sum(is_relevant(s, js) for s in p.skills.technical[:3])
        tail = sum(is_relevant(s, js) for s in r["app"]["skills"][:3])
        tot_base += base
        tot_tail += tail
        print(f"  {r['pid']:18s} {r['job_id']}: baseline {base}/3, tailored {tail}/3")
    n = len(ok_recs)
    print(f"  average: baseline {tot_base / n:.2f}/3, tailored {tot_tail / n:.2f}/3 (over {n} cases)")

    print("\nRough check, strength words in summary + cover letter (validator does not catch these):")
    total = 0
    for r in ok_recs:
        c = strength_count(r["app"]["summary"] + " " + r["app"]["cover_letter"])
        total += c
        print(f"  {r['pid']:18s} {r['job_id']}: {c}")
    print(f"  total {total} in {n} cases")

    words = [len(r["app"]["cover_letter"].split()) for r in ok_recs]
    print(f"\nCover letter length (words): min {min(words)}, max {max(words)} (allowed 120 to 280)")

    export_judge_file(ok_recs, profiles, jobs)
    print(f"Saved: {OUT_PATH}")


def main() -> None:
    profiles = {p["id"]: CandidateProfile(**p["profile"])
                for p in json.loads(PROFILES_PATH.read_text(encoding="utf-8"))}
    eval_set = json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))
    jobs = load_jobs()
    cases = [(pid, ids[0]) for pid, ids in eval_set.items()]
    results = load_results()
    run_cases(cases, profiles, jobs, results)
    summarise(cases, profiles, jobs, results)


if __name__ == "__main__":
    main()