"""Interview Prep evaluation on the frozen 15-case set (same profiles and jobs as Skill Gap).

Metrics were fixed BEFORE looking at any results:
1. First-attempt violation rate: share of cases whose first answer failed the code
   validator (before any retry). Final valid rate and average attempts.
2. Difficulty mix: counts of easy / medium / hard questions (a distribution, not quality).
3. Revision topics: counts per reason and average number of topics (a distribution).
4. Rough text checks (substring based, so only rough indicators):
   a. Tips that comment on missing profile detail (e.g. "description is brief"), which the
      prompt forbids. The rule is only in the prompt, not in the validator.
   b. Share of non-HR questions whose text names a skill of the job or a project of the
      student. The same check is run on a fixed generic question list (the baseline),
      which cannot be personalised. This is a feature difference, not a quality result.
5. Quality (are the questions good and the tips useful?) is NOT measured by code.
   5 cases are drawn with random.Random(42); an AI judge (different model from the
   generator, but a single judge) rates all 5 and Sunita rates the first 2 by hand.
   Treat this as a small experiment.

Resume-safe: results are saved after every case; cases that failed only because of
LLM/infrastructure errors stay incomplete and are retried on the next run. Metrics and
the rating samples are produced only when all 15 cases are complete.
"""
import csv
import json
import random
import re
import time
from collections import Counter
from pathlib import Path

from src.interview.agent import InterviewPrepError, prepare_interview
from src.llm import LLMError
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile

PROFILES_PATH = Path("data/eval/profiles.json")
EVAL_SET_PATH = Path("data/eval/skill_gap_eval_set.json")
OUT_PATH = Path("data/eval/interview_results.json")
JUDGE_MD = Path("data/eval/interview_judge_input.md")
MANUAL_CSV = Path("data/eval/interview_manual_rating.csv")
PACE_SECONDS = 15  # stay under ~5 requests per minute
MAX_RETRIES = 3    # same default as prepare_interview()
COMPLETE = ("ok", "invalid_after_retries")
SEED, SAMPLE_SIZE, MANUAL_SIZE = 42, 5, 2

DATA_LIMIT_PHRASES = ["description is", "descriptions are", "minimal", "brief", "limited detail",
                      "not much detail", "profile does not", "profile doesn't", "no description"]

GENERIC_BASELINE = [
    "Tell me about yourself.",
    "Why do you want this internship?",
    "What are your strengths and weaknesses?",
    "Describe a project you are proud of.",
    "Where do you see yourself in five years?",
    "Tell me about a time you worked in a team.",
    "What programming languages do you know?",
    "How do you handle deadlines?",
    "Explain a technical concept you recently learned.",
    "Do you have any questions for us?",
    "Why should we hire you?",
]


def load_results() -> dict:
    if OUT_PATH.exists():
        return json.loads(OUT_PATH.read_text(encoding="utf-8"))
    return {}


def save_results(results: dict) -> None:
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def names_something(text: str, names: list[str]) -> bool:
    for n in names:
        if n and re.search(r"(?<![a-z0-9])" + re.escape(n.lower()) + r"(?![a-z0-9])", text.lower()):
            return True
    return False


def grounding_names(profile: CandidateProfile, job: dict) -> list[str]:
    return (list(job.get("required_skills", [])) + list(job.get("preferred_skills", []))
            + [p.title for p in profile.projects])


def run_cases(cases, profiles, jobs, results) -> None:
    for i, (pid, jid) in enumerate(cases, 1):
        key = f"{pid}|{jid}"
        if results.get(key, {}).get("status") in COMPLETE:
            print(f"[{i}/{len(cases)}] {key}: already done, skipping")
            continue
        print(f"[{i}/{len(cases)}] {key} ...", flush=True)
        base = {"pid": pid, "job_id": jid}
        try:
            run = prepare_interview(profiles[pid], jobs[jid])
            rec = {**base, "status": "ok", "attempts": run.attempts,
                   "first_attempt_failed": bool(run.first_attempt_problems),
                   "first_attempt_problems": run.first_attempt_problems,
                   "prep": run.prep.model_dump()}
            print(f"    ok | attempts={run.attempts} first-attempt problems={len(run.first_attempt_problems)}")
        except InterviewPrepError as e:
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


def export_samples(ok_recs, profiles, jobs) -> None:
    keys = sorted(f"{r['pid']}|{r['job_id']}" for r in ok_recs)
    sample = random.Random(SEED).sample(keys, min(SAMPLE_SIZE, len(keys)))
    by_key = {f"{r['pid']}|{r['job_id']}": r for r in ok_recs}
    lines = ["# Interview prep outputs to rate", "",
             "Rate each case 1-5 on: question_relevance (questions fit this job and this student, "
             "not generic), tip_usefulness (tips tell the student what to revise and how to answer), "
             "topic_fit (revise topics are sensible for this job and student). "
             "Also say yes/no for ungrounded_claim (anything not supported by the data in the case).", ""]
    for n, key in enumerate(sample, 1):
        r = by_key[key]
        p, job = profiles[r["pid"]], jobs[r["job_id"]]
        lines += [f"## Case {n} ({key})", "",
                  f"**Student education:** {', '.join(e.degree for e in p.education)}",
                  f"**Student technical skills:** {', '.join(p.skills.technical)}",
                  "**Student projects:** " + "; ".join(
                      f"{x.title} ({', '.join(x.technologies)})" for x in p.projects),
                  "", f"**Job:** {job['title']} ({job.get('domain')})",
                  "**Responsibilities:** " + " | ".join(job.get("responsibilities", [])),
                  f"**Required skills:** {', '.join(job['required_skills'])}",
                  f"**Preferred skills:** {', '.join(job.get('preferred_skills', []))}", "",
                  "### Agent output"]
        for k, q in enumerate(r["prep"]["questions"], 1):
            lines += [f"{k}. [{q['type']} | {q['difficulty']}] {q['question']}",
                      f"   - based_on: {q['based_on']}", f"   - tip: {q['prep_tip']}"]
        lines += ["", "Revise topics:"]
        lines += [f"- {t['topic']} ({t['reason']}): {t['why']}" for t in r["prep"]["revise_topics"]]
        lines += ["", f"Strategy: {r['prep']['strategy']}", ""]
    JUDGE_MD.write_text("\n".join(lines), encoding="utf-8")
    with MANUAL_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_no", "case_key", "question_relevance", "tip_usefulness",
                    "topic_fit", "ungrounded_claim", "notes"])
        for n, key in enumerate(sample[:MANUAL_SIZE], 1):
            w.writerow([n, key, "", "", "", "", ""])
    print(f"\nRating sample ({len(sample)} cases; you rate the first {MANUAL_SIZE} by hand):")
    for n, key in enumerate(sample, 1):
        print(f"  case {n}: {key}{'   <- you rate this one manually' if n <= MANUAL_SIZE else ''}")
    print(f"Saved: {JUDGE_MD}, {MANUAL_CSV}")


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

    print(f"\n=== Interview prep results ({len(recs)} cases) ===")
    print(f"First-attempt violation rate : {first_fail}/{len(recs)}")
    print(f"Final valid after retries    : {len(ok_recs)}/{len(recs)}")
    print(f"Average attempts             : {sum(r['attempts'] for r in recs) / len(recs):.2f}")
    shown = [(r["pid"], r["job_id"], r.get("first_attempt_problems") or r.get("final_problems"))
             for r in recs if r["first_attempt_failed"]]
    if shown:
        print("\nFirst-attempt problems:")
        for pid, jid, probs in shown:
            print(f"  {pid} {jid}: {probs}")

    questions = [(r, q) for r in ok_recs for q in r["prep"]["questions"]]
    diff = Counter(q["difficulty"] for _, q in questions)
    print(f"\nQuestions in valid cases: {len(questions)}; difficulty: "
          f"easy={diff['easy']} medium={diff['medium']} hard={diff['hard']} (a distribution, not quality)")

    topics = [t for r in ok_recs for t in r["prep"]["revise_topics"]]
    reasons = Counter(t["reason"] for t in topics)
    print(f"Revision topics: {len(topics)} in total, {len(topics) / len(ok_recs):.1f} per case; "
          f"skill_gap={reasons['skill_gap']} job_requirement={reasons['job_requirement']} "
          f"project={reasons['project']}")

    limit_hits = [(r["pid"], r["job_id"], q["type"]) for r, q in questions
                  if any(ph in q["prep_tip"].lower() for ph in DATA_LIMIT_PHRASES)]
    print(f"\nRough check 4a, tips that may comment on missing profile detail: "
          f"{len(limit_hits)}/{len(questions)} (substring match, may include false hits)")
    for h in limit_hits[:6]:
        print("   ", h)

    non_hr = [(r, q) for r, q in questions if q["type"] != "hr"]
    agent_hits = sum(names_something(q["question"], grounding_names(profiles[r["pid"]], jobs[r["job_id"]]))
                     for r, q in non_hr)
    base_total = base_hits = 0
    for r in ok_recs:
        names = grounding_names(profiles[r["pid"]], jobs[r["job_id"]])
        for text in GENERIC_BASELINE:
            base_total += 1
            base_hits += names_something(text, names)
    print(f"Rough check 4b, questions naming a job skill or student project: "
          f"agent {agent_hits}/{len(non_hr)} (non-HR questions), "
          f"generic baseline {base_hits}/{base_total} (all {len(GENERIC_BASELINE)} fixed questions per case)")

    export_samples(ok_recs, profiles, jobs)
    print(f"\nSaved: {OUT_PATH}")


def main() -> None:
    profiles = {p["id"]: CandidateProfile(**p["profile"])
                for p in json.loads(PROFILES_PATH.read_text(encoding="utf-8"))}
    eval_set = json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))
    jobs = load_jobs()
    cases = [(pid, jid) for pid, ids in eval_set.items() for jid in ids]
    results = load_results()
    run_cases(cases, profiles, jobs, results)
    summarise(cases, profiles, jobs, results)


if __name__ == "__main__":
    main()