"""End-to-end workflow test (Milestone 4.2): resume PDF -> parsing -> database -> retrieval and
matching -> skill gap -> resume and cover letter -> interview preparation -> application tracker.

Run: python -m scripts.e2e_workflow          (about 33 Gemini calls, 15 to 20 minutes; not on demo day)

FROZEN BEFORE THE FIRST RUN
Students: the synthetic resumes data/resumes/resume_01.pdf, resume_04.pdf and resume_07.pdf
(every third resume, chosen without looking at them). Top job: the best job of the matching step
(k=5). A separate database file (data/eval/e2e_run.db) is used, never data/acca.db. To start over,
delete data/eval/e2e_results.json AND data/eval/e2e_run.db together.

Per student and step we record: status, seconds, number of AI calls (as far as the agent reports it),
first-attempt validation problems of each agent (before any retry).

Consistency checks (code, no AI). "independent" = not forced by the agents' own validators, so a pass
is evidence; "enforced" = the validators already guarantee it, so a pass only shows that the guard
still works end to end and is NOT an accuracy result.
  1 same_job          independent  matching top job, skill gap, resume and interview use the same job id
  2 profile_round_trip independent  the profile read back from the database equals the parsed profile
  3 matcher_vs_rules  independent  skills the AI scorer calls "matched" that the rule-based check says
                                   the student lacks (0 expected); the reverse count is only reported
  4 resume_skills     enforced     every skill of the tailored resume is a skill of the student
  5 resume_vs_gap     enforced     the resume does not claim a skill that is in the skill gap
  6 interview_covers  enforced     every missing required skill is a revision topic of the interview prep
  7 tracker_docs      independent  resume and cover letter read back from the tracker equal the generated ones
  8 tracker_board     independent  status 'Applied' and dashboard total 1 / active 1 for this student
Parsing is also compared with the ground-truth JSON next to each PDF (name, email, phone), if the keys exist.

Limits: 3 synthetic resumes, one run, one top job per student; each step has its own validators, so
"step succeeded" mostly means "valid output", not "good advice". Results: data/eval/e2e_results.json.
Resume-safe: saved after every step; steps that failed only because of an LLM/infrastructure error are
retried on the next run; metrics only when all students are complete.
"""
import json
import time
from datetime import date
from pathlib import Path

from src import db

E2E_DB = Path("data/eval/e2e_run.db")
db.DB_PATH = E2E_DB          # set before anything uses the database

from src.llm import LLMError  # noqa: E402
from src.interview.agent import prepare_interview  # noqa: E402
from src.matching.agent import match_profile  # noqa: E402
from src.matching.retrieve import load_jobs  # noqa: E402
from src.profile.schema import CandidateProfile  # noqa: E402
from src.resume.agent import tailor_application  # noqa: E402
from src.resume.validate import possesses  # noqa: E402
from src.resume_parser.extract_text import extract_text_from_pdf  # noqa: E402
from src.resume_parser.parse_resume import parse_resume  # noqa: E402
from src.skill_gap.agent import analyze_gap  # noqa: E402
from src.skill_gap.baseline import baseline_gap, student_skills  # noqa: E402
from src.skill_gap.normalize import strict_key  # noqa: E402
from src.tracker import store  # noqa: E402
from src.tracker.logic import dashboard  # noqa: E402

RESUMES = ["resume_01", "resume_04", "resume_07"]
RESUME_DIR = Path("data/resumes")
OUT_PATH = Path("data/eval/e2e_results.json")
K = 5
PACE_SECONDS = 15
STEPS = ["parse", "store", "match", "gap", "resume", "interview", "tracker"]
LLM_STEPS = {"parse", "match", "gap", "resume", "interview"}
COMPLETE = ("ok", "failed")


def load_results() -> dict:
    return json.loads(OUT_PATH.read_text(encoding="utf-8")) if OUT_PATH.exists() else {}


def save_results(results: dict) -> None:
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def ground_truth_check(name: str, profile: CandidateProfile) -> dict:
    path = RESUME_DIR / f"{name}.json"
    if not path.exists():
        return {"available": False}
    gt = json.loads(path.read_text(encoding="utf-8"))
    gt = gt.get("profile", gt) if isinstance(gt, dict) else {}
    out = {"available": True}
    for key in ("name", "email", "phone"):
        if gt.get(key):
            out[key] = str(gt[key]).strip().lower() == str(getattr(profile, key) or "").strip().lower()
    return out


# ---- one function per step: (data, number of AI calls) ----
def step_parse(name, ctx):
    pdf = RESUME_DIR / f"{name}.pdf"
    text = extract_text_from_pdf(pdf)
    profile = parse_resume(text)
    return {"profile": profile.model_dump(), "text_chars": len(text),
            "ground_truth": ground_truth_check(name, profile)}, 1


def step_store(name, ctx):
    pdf = RESUME_DIR / f"{name}.pdf"
    text = extract_text_from_pdf(pdf)
    p = ctx["profile"]
    sid = db.create_student(p.name, p.email or "", p.phone or "")
    rid = db.save_resume(sid, pdf.name, str(pdf), text)
    db.save_profile(sid, rid, p.model_dump_json())
    back = CandidateProfile.model_validate_json(db.get_profile(sid)["profile_json"])
    return {"student_id": sid, "round_trip_equal": back == p}, 0


def step_match(name, ctx):
    items = match_profile(ctx["profile"], k=K, workers=2)
    rows = [{"job_id": it["job"]["job_id"], "score": it["match"].score,
             "matched_skills": list(it["match"].matched_skills),
             "missing_skills": list(it["match"].missing_skills)} for it in items]
    return {"results": rows, "top_job_id": rows[0]["job_id"]}, len(rows)


def step_gap(name, ctx):
    run = analyze_gap(ctx["profile"], ctx["job"])
    return {"job_id": run.analysis.job_id, "gap_skills": [g.skill for g in run.analysis.gaps],
            "missing_required": list(run.baseline.missing_required), "attempts": run.attempts,
            "first_attempt_problems": list(run.first_attempt_problems)}, run.attempts


def step_resume(name, ctx):
    run = tailor_application(ctx["profile"], ctx["job"])
    return {"job_id": run.app.job_id, "skills": list(run.app.skills),
            "keywords_used": list(run.app.keywords_used), "resume_text": run.resume_text,
            "cover_letter": run.app.cover_letter, "attempts": run.attempts,
            "first_attempt_problems": list(run.first_attempt_problems)}, run.attempts


def step_interview(name, ctx):
    run = prepare_interview(ctx["profile"], ctx["job"])
    return {"job_id": run.prep.job_id, "n_questions": len(run.prep.questions),
            "revise_topics": [t.topic for t in run.prep.revise_topics], "attempts": run.attempts,
            "first_attempt_problems": list(run.first_attempt_problems)}, run.attempts


def step_tracker(name, ctx):
    sid, job, res = ctx["student_id"], ctx["job"], ctx["steps"]["resume"]["data"]
    app_id, created = store.save_application_documents(sid, job, res["resume_text"], res["cover_letter"])
    store.update_application(app_id, status="Applied")
    store.add_note(app_id, "End-to-end test note")
    apps = store.list_applications(sid)
    return {"application_id": app_id, "created": created, "status": store.get_application(app_id)["status"],
            "dashboard": dashboard(apps, date.today()),
            "resume_equal": store.latest_document(app_id, "resume")["content"] == res["resume_text"],
            "letter_equal": store.latest_document(app_id, "cover_letter")["content"] == res["cover_letter"]}, 0


RUNNERS = {"parse": step_parse, "store": step_store, "match": step_match, "gap": step_gap,
           "resume": step_resume, "interview": step_interview, "tracker": step_tracker}


def build_ctx(steps: dict, jobs: dict) -> dict:
    ctx = {"steps": steps}
    if "parse" in steps and steps["parse"]["status"] == "ok":
        ctx["profile"] = CandidateProfile.model_validate(steps["parse"]["data"]["profile"])
    if "store" in steps and steps["store"]["status"] == "ok":
        ctx["student_id"] = steps["store"]["data"]["student_id"]
    if "match" in steps and steps["match"]["status"] == "ok":
        ctx["job"] = jobs[steps["match"]["data"]["top_job_id"]]
    return ctx


def run_student(name: str, results: dict, jobs: dict) -> bool:
    """Returns False when the daily quota looks exhausted (stop everything)."""
    steps = results.setdefault(name, {"steps": {}})["steps"]
    for step in STEPS:
        rec = steps.get(step)
        if rec and rec["status"] == "ok":
            continue
        if rec and rec["status"] == "failed":
            print(f"  {name}: step '{step}' failed earlier; later steps are skipped")
            return True
        ctx = build_ctx(steps, jobs)
        print(f"  {name}: {step} ...", flush=True)
        started = time.time()
        try:
            data, calls = RUNNERS[step](name, ctx)
            rec = {"status": "ok", "seconds": round(time.time() - started, 1), "ai_calls": calls, "data": data}
        except LLMError as e:
            rec = {"status": "error", "category": e.category, "error": str(e)[:300],
                   "seconds": round(time.time() - started, 1)}
        except Exception as e:  # noqa: BLE001  (a validation failure after all retries, or a bug)
            rec = {"status": "failed", "error_type": type(e).__name__, "error": str(e)[:400],
                   "seconds": round(time.time() - started, 1)}
        steps[step] = rec
        save_results(results)
        print(f"    -> {rec['status']} in {rec['seconds']} s" + (f" ({rec.get('error_type', rec.get('category'))})"
                                                               if rec["status"] != "ok" else ""))
        if rec["status"] == "error":
            if rec["category"] == "daily_quota":
                print("\nDaily quota looks exhausted. Stopping; rerun later to resume.")
                return False
            return True            # infrastructure error: stop this student, retry on the next run
        if rec["status"] == "failed":
            return True
        if step in LLM_STEPS:
            time.sleep(PACE_SECONDS)
    return True


def consistency(steps: dict, jobs: dict) -> list[tuple[str, str, bool, str]]:
    """Returns (name, kind, passed, detail). Needs all steps ok."""
    d = {s: steps[s]["data"] for s in STEPS}
    profile = CandidateProfile.model_validate(d["parse"]["profile"])
    mine = student_skills(profile)
    job = jobs[d["match"]["top_job_id"]]
    top = next(r for r in d["match"]["results"] if r["job_id"] == d["match"]["top_job_id"])
    out = []
    ids = {d["match"]["top_job_id"], d["gap"]["job_id"], d["resume"]["job_id"], d["interview"]["job_id"]}
    out.append(("same_job", "independent", len(ids) == 1, f"job ids seen: {sorted(ids)}"))
    out.append(("profile_round_trip", "independent", d["store"]["round_trip_equal"], ""))
    ai_yes_rule_no = [s for s in top["matched_skills"] if not possesses(s, mine)]
    ai_no_rule_yes = [s for s in top["missing_skills"] if possesses(s, mine)]
    out.append(("matcher_vs_rules", "independent", not ai_yes_rule_no,
                f"AI 'matched' but rules say lacking: {ai_yes_rule_no}; "
                f"AI 'missing' but rules say has (info only): {ai_no_rule_yes}"))
    pool = {strict_key(s) for s in mine}
    bad = [s for s in d["resume"]["skills"] if strict_key(s) not in pool]
    out.append(("resume_skills", "enforced", not bad, f"not in profile: {bad}"))
    gap_keys = {strict_key(s) for s in d["gap"]["gap_skills"]}
    claimed = [s for s in d["resume"]["skills"] + d["resume"]["keywords_used"] if strict_key(s) in gap_keys]
    out.append(("resume_vs_gap", "enforced", not claimed, f"claimed but in the gap: {claimed}"))
    base = baseline_gap(profile, job)
    uncovered = [s for s in base.missing_required if not possesses(s, d["interview"]["revise_topics"])]
    out.append(("interview_covers", "enforced", not uncovered, f"required gaps without a revision topic: {uncovered}"))
    out.append(("tracker_docs", "independent", d["tracker"]["resume_equal"] and d["tracker"]["letter_equal"], ""))
    board = d["tracker"]["dashboard"]
    out.append(("tracker_board", "independent",
                d["tracker"]["status"] == "Applied" and board["total"] == 1 and board["active"] == 1,
                f"status {d['tracker']['status']}, dashboard {board['total']}/{board['active']}"))
    return out


def student_state(results: dict, name: str) -> str:
    """'failed' (a step failed validation after all retries), 'ok' (all steps ok) or 'incomplete'."""
    steps = results.get(name, {}).get("steps", {})
    if any(r["status"] == "failed" for r in steps.values()):
        return "failed"
    return "ok" if all(steps.get(s, {}).get("status") == "ok" for s in STEPS) else "incomplete"


def summarise(results: dict, jobs: dict) -> None:
    incomplete = [n for n in RESUMES if student_state(results, n) == "incomplete"]
    if incomplete:
        print(f"\nINCOMPLETE students: {incomplete}. Metrics NOT computed. Rerun the same command to resume.")
        return
    print(f"\n=== End-to-end results ({len(RESUMES)} synthetic resumes, one run) ===")
    print(f"{'student':<10}" + "".join(f"{s:>11}" for s in STEPS))
    totals = {s: [0.0, 0, 0] for s in STEPS}   # seconds, ok, calls
    for n in RESUMES:
        steps = results[n]["steps"]
        cells = []
        for s in STEPS:
            r = steps.get(s)
            if r is None:
                cells.append("skipped")
            elif r["status"] == "ok":
                cells.append(f"ok {r['seconds']:.0f}s")
                totals[s][0] += r["seconds"]; totals[s][1] += 1; totals[s][2] += r.get("ai_calls", 0)
            else:
                cells.append("FAILED")
        print(f"{n:<10}" + "".join(f"{c:>11}" for c in cells))
    done = [n for n in RESUMES if all(results[n]["steps"].get(s, {}).get("status") == "ok" for s in STEPS)]
    print(f"\nWorkflows completed: {len(done)}/{len(RESUMES)}")
    for s in STEPS:
        sec, ok, calls = totals[s]
        if ok:
            print(f"  {s:<10} average {sec / ok:5.1f} s, {calls / ok:.1f} AI calls per student ({ok} ok)")
    first = [(n, s, r["data"]["first_attempt_problems"]) for n in RESUMES
             for s, r in results[n]["steps"].items() if r["status"] == "ok" and r["data"].get("first_attempt_problems")]
    print(f"Steps whose first AI answer failed validation (before any retry): {len(first)}")
    for n, s, p in first:
        print(f"  {n} {s}: {p}")
    for n in RESUMES:
        gt = results[n]["steps"].get("parse", {}).get("data", {}).get("ground_truth")
        if gt:
            print(f"Parsing vs ground truth {n}: {gt}")
        for s, r in results[n]["steps"].items():
            if r["status"] == "failed":
                print(f"FAILED {n} step {s}: {r['error_type']}: {r['error'][:200]}")
    print("\nConsistency checks (workflows that completed):")
    tally = {"independent": [0, 0], "enforced": [0, 0]}
    for n in done:
        for name, kind, ok, detail in consistency(results[n]["steps"], jobs):
            tally[kind][0] += ok
            tally[kind][1] += 1
            print(f"  {n} {name:<20} [{kind}] {'PASS' if ok else 'FAIL'} {detail}")
    print(f"\nIndependent checks passed: {tally['independent'][0]}/{tally['independent'][1]}")
    print(f"Enforced-by-validator checks passed: {tally['enforced'][0]}/{tally['enforced'][1]} "
          "(shows the guards work end to end; not an accuracy result)")
    print(f"\nSaved: {OUT_PATH}")


def main() -> None:
    db.init_db()
    jobs = load_jobs()
    results = load_results()
    for name in RESUMES:
        if not run_student(name, results, jobs):
            break
    summarise(results, jobs)


if __name__ == "__main__":
    main()