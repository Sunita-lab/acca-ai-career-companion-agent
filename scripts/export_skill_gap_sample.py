"""Export a frozen sample of Skill Gap outputs for quality rating (no API calls).

Rules fixed BEFORE any rating is done:
- Sample: 10 of the cases where the agent was called, random.Random(42).sample
  over sorted case keys.
- Manual check by Sunita: the first 3 cases of the sample order.
  The AI judge rates all 10.
- Scores, 1-5 per case for the whole answer:
  1. why_grounded: 'why it matters' is supported by the posting, no invented duties.
  2. steps_actionable: learning steps are concrete, ordered and realistic for a student.
  3. idea_fit: project ideas are small (1-2 weeks), relevant to the job and build
     on the student's real skills/projects without forcing it.
  4. priority_order: the priority order is sensible (foundations first).
  Plus ungrounded_claim (yes/no): any statement not supported by the data shown.
- The baseline gives only a list of missing skills (no advice), so it is not rated.
- The AI judge is a different model from the generator (Gemini), but a single AI
  judge. Treat the result as a small experiment.
"""
import csv
import json
import random
from pathlib import Path

from src.matching.retrieve import load_jobs

RESULTS = Path("data/eval/skill_gap_results.json")
PROFILES = Path("data/eval/profiles.json")
OUT_MD = Path("data/eval/skill_gap_judge_input.md")
OUT_SAMPLE = Path("data/eval/skill_gap_sample.json")
OUT_CSV = Path("data/eval/skill_gap_manual_rating.csv")
SAMPLE_SIZE, MANUAL_SIZE, SEED = 10, 3, 42


def main() -> None:
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    profiles = {p["id"]: p["profile"] for p in json.loads(PROFILES.read_text(encoding="utf-8"))}
    jobs = load_jobs()

    eligible = sorted(k for k, r in results.items()
                      if r.get("status") == "ok" and r.get("attempts", 0) > 0)
    sample = random.Random(SEED).sample(eligible, min(SAMPLE_SIZE, len(eligible)))
    manual = sample[:MANUAL_SIZE]

    lines = ["# Skill Gap outputs to rate", "",
             "Rate each case 1-5 on: why_grounded, steps_actionable, idea_fit, priority_order. "
             "Also say yes/no for ungrounded_claim (anything not supported by the data in the case).", ""]
    for n, key in enumerate(sample, 1):
        r = results[key]
        prof, job = profiles[r["pid"]], jobs[r["job_id"]]
        lines += [f"## Case {n} ({key})", "",
                  f"**Student technical skills:** {', '.join(prof['skills']['technical'])}",
                  "**Student projects:** " + "; ".join(
                      f"{p['title']} ({', '.join(p.get('technologies', []))})"
                      for p in prof.get("projects", [])),
                  "", f"**Job:** {job['title']} ({job.get('domain')})",
                  "**Responsibilities:** " + " | ".join(job.get("responsibilities", [])),
                  f"**Required skills:** {', '.join(job['required_skills'])}",
                  f"**Preferred skills:** {', '.join(job.get('preferred_skills', []))}", "",
                  "### Agent output"]
        for g in sorted(r["analysis"]["gaps"], key=lambda x: x["priority"]):
            lines += [f"{g['priority']}. **{g['skill']}** ({g['importance']})",
                      f"   - Why: {g['why_it_matters']}",
                      "   - Steps: " + " / ".join(g["learning_steps"]),
                      f"   - Project idea: {g['project_idea']}"]
        lines += ["", f"Summary: {r['analysis']['summary']}", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")

    OUT_SAMPLE.write_text(json.dumps(
        {"seed": SEED, "eligible": len(eligible), "sample": sample, "manual": manual}, indent=2),
        encoding="utf-8")

    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_no", "case_key", "why_grounded", "steps_actionable", "idea_fit",
                    "priority_order", "ungrounded_claim", "notes"])
        for n, key in enumerate(sample, 1):
            if key in manual:
                w.writerow([n, key, "", "", "", "", "", ""])

    print(f"Eligible cases (agent was called): {len(eligible)}")
    for n, key in enumerate(sample, 1):
        print(f"  case {n}: {key}{'   <- you rate this one manually' if key in manual else ''}")
    print(f"Saved: {OUT_MD}, {OUT_SAMPLE}, {OUT_CSV}")


if __name__ == "__main__":
    main()