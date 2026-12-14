"""Routing evaluation of the Career Assistant with the 12-tool router (Milestone 4).

Run: python -m scripts.eval_routing_m4

Queries (all frozen before any run of this script):
  - the 20 queries of data/eval/routing_queries.json (written in M3 for the 8-tool router, unchanged)
  - the queries of data/eval/routing_queries_m4.json (written for the 4 tracker tools; 15 of them, Q21 to Q35)
Metrics, same rules as scripts/eval_routing.py (that script and its M3 results file stay untouched):
  1. tool accuracy: the first tool (or 'none') equals the expected tool (dry run: tools are NOT executed)
  2. full accuracy: tool accuracy AND the expected job id(s) in the arguments
  3. first-attempt validation failures and average LLM calls per query
  4. keyword baseline (src/assistant/baseline_router.py) scored with the same rules
  5. safety check: among queries whose expected tool does NOT change the tracker, how many times the
     router chose track_internship or update_application anyway
Scores are shown for the 20 old queries, the 15 new queries and all 35 together. The 20 old numbers
now refer to the 12-tool router and the changed router prompt; the M3 numbers (20/20) refer to the
8-tool router. Only 15 new queries, written by the developer, one profile, three memory states:
treat the numbers as a small experiment. Dates and status values in the arguments are not checked.

Results go to data/eval/routing_results_m4.json. Resume-safe: saved after every query; queries that
failed only because of LLM/infrastructure errors are retried; metrics only when all 35 are complete.
"""
import json
from pathlib import Path

import scripts.eval_routing as base
from src.assistant.baseline_router import baseline_route
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile

OLD_QUERIES = Path("data/eval/routing_queries.json")
NEW_QUERIES = Path("data/eval/routing_queries_m4.json")
OUT_PATH = Path("data/eval/routing_results_m4.json")
WRITE_TOOLS = {"track_internship", "update_application"}


def load_queries():
    old = json.loads(OLD_QUERIES.read_text(encoding="utf-8"))
    new = json.loads(NEW_QUERIES.read_text(encoding="utf-8"))
    assert old["states"] == new["states"], "the memory states must be identical in both files"
    ids = [q["id"] for q in old["queries"] + new["queries"]]
    assert len(ids) == len(set(ids)), "query ids must be unique"
    return old["states"], old["queries"], new["queries"]


def wrong_writes(queries, got) -> list[str]:
    """Queries that must not change the tracker but got a tracker-changing tool."""
    return [q["id"] for q in queries
            if q["expected_tool"] not in WRITE_TOOLS and got[q["id"]][0] in WRITE_TOOLS]


def summarise(states, old_q, new_q, profile, jobs, results) -> None:
    queries = old_q + new_q
    incomplete = [q["id"] for q in queries if results.get(q["id"], {}).get("status") not in base.COMPLETE]
    if incomplete:
        print(f"\nINCOMPLETE: {len(incomplete)} of {len(queries)} queries not finished: {incomplete}")
        print("Metrics NOT computed. Rerun the same command to resume.")
        return
    llm_got = {q["id"]: (results[q["id"]]["tool"], results[q["id"]]["args"]) for q in queries}
    base_got = {q["id"]: baseline_route(q["message"], base.build_session(states[q["state"]], profile, jobs))
                for q in queries}
    print(f"\n=== Routing results with the 12-tool router ({len(queries)} queries) ===")
    for title, subset in ((f"{len(old_q)} original queries", old_q), (f"{len(new_q)} tracker queries", new_q),
                          (f"all {len(queries)} queries", queries)):
        n = len(subset)
        base.print_score(f"LLM router, {title}", n, base.score(subset, llm_got))
        base.print_score(f"Keyword baseline, {title}", n, base.score(subset, base_got))
        recs = [results[q["id"]] for q in subset]
        print(f"  LLM router first-attempt validation failures: {sum(r['first_attempt_failed'] for r in recs)}/{n}; "
              f"average LLM calls per query {sum(r['attempts'] for r in recs) / n:.2f}")
    not_write = [q for q in queries if q["expected_tool"] not in WRITE_TOOLS]
    print(f"\nSafety: queries that must not change the tracker: {len(not_write)}")
    print(f"  LLM router chose a tracker-changing tool for: {wrong_writes(queries, llm_got) or 'none'}")
    print(f"  Keyword baseline chose a tracker-changing tool for: {wrong_writes(queries, base_got) or 'none'}")
    for q in queries:
        r = results[q["id"]]
        if r["first_attempt_failed"]:
            print(f"  {q['id']} first-attempt problems: {r['first_attempt_problems']}")
    print(f"\nSaved: {OUT_PATH}")


def main() -> None:
    states, old_q, new_q = load_queries()
    profiles = {p["id"]: CandidateProfile(**p["profile"])
                for p in json.loads(base.PROFILES_PATH.read_text(encoding="utf-8"))}
    profile = profiles[states["A"]["profile_id"]]
    jobs = load_jobs()
    base.OUT_PATH = OUT_PATH          # keep the M3 results file untouched
    results = base.load_results()
    base.run_cases(old_q + new_q, states, profile, jobs, results)
    summarise(states, old_q, new_q, profile, jobs, results)


if __name__ == "__main__":
    main()