"""Routing evaluation of the Career Assistant on the 20 frozen queries (data/eval/routing_queries.json).

Metrics were fixed BEFORE the router was run on the queries:
1. Tool accuracy: the first tool (or 'none') chosen for the message equals the expected tool.
   Only the first routing step is tested (a dry run: tools are NOT executed).
2. Full accuracy: tool accuracy AND the job id(s) in the arguments equal the expected ones
   (compared as sets for job_ids). Queries without expected arguments only need the right tool.
3. Router output quality: share of queries whose first answer failed the code validator
   (before any retry) and the average number of LLM calls per query.
4. Baseline: a keyword router (src/assistant/baseline_router.py, no LLM, no memory) is scored
   on the same queries with the same rules.
The queries were written by the developer, are few (20), and cover one student profile and
three memory states, so treat the numbers as a small experiment.

Resume-safe: results are saved after every query; queries that failed only because of
LLM/infrastructure errors stay incomplete and are retried on the next run. Metrics are
produced only when all queries are complete.
"""
import json
import time
from pathlib import Path

from src.assistant.baseline_router import baseline_route
from src.assistant.router import RouterError, route
from src.assistant.session import Session
from src.llm import LLMError
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile

PROFILES_PATH = Path("data/eval/profiles.json")
QUERIES_PATH = Path("data/eval/routing_queries.json")
OUT_PATH = Path("data/eval/routing_results.json")
PACE_SECONDS = 15  # stay under ~5 requests per minute
COMPLETE = ("ok", "router_failed")


def load_results() -> dict:
    if OUT_PATH.exists():
        return json.loads(OUT_PATH.read_text(encoding="utf-8"))
    return {}


def save_results(results: dict) -> None:
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def build_session(state: dict, profile: CandidateProfile, jobs: dict) -> Session:
    s = Session(profile=profile, jobs=jobs)
    s.selected_job_id = state["selected_job_id"]
    s.last_job_ids = list(state["last_job_ids"])
    return s


def args_match(expected: dict, got: dict | None) -> bool:
    if got is None:
        return False
    for key, value in expected.items():
        if key == "job_ids":
            if set(got.get("job_ids", [])) != set(value):
                return False
        elif got.get(key) != value:
            return False
    return True


def run_cases(queries, states, profile, jobs, results) -> None:
    for i, q in enumerate(queries, 1):
        if results.get(q["id"], {}).get("status") in COMPLETE:
            print(f"[{i}/{len(queries)}] {q['id']}: already done, skipping")
            continue
        print(f"[{i}/{len(queries)}] {q['id']} ({q['state']}) {q['message']!r} ...", flush=True)
        session = build_session(states[q["state"]], profile, jobs)
        try:
            d = route(q["message"], session)
            rec = {"status": "ok", "tool": d.tool, "args": d.args, "reason": d.reason, "attempts": d.attempts,
                   "first_attempt_failed": bool(d.first_attempt_problems),
                   "first_attempt_problems": d.first_attempt_problems}
            print(f"    -> {d.tool} {d.args} | attempts={d.attempts}")
        except RouterError as e:
            rec = {"status": "router_failed", "tool": None, "args": None, "attempts": 3,
                   "first_attempt_failed": True, "first_attempt_problems": e.problems}
            print(f"    ROUTER FAILED after 3 attempts: {e.problems}")
        except LLMError as e:
            rec = {"status": "error", "category": e.category, "error": str(e)[:300]}
            print(f"    LLM ERROR ({e.category}): {str(e)[:200]}")
        results[q["id"]] = rec
        save_results(results)
        if rec["status"] == "error" and rec["category"] == "daily_quota":
            print("\nDaily quota looks exhausted on both models. Stopping; rerun later to resume.")
            return
        if i < len(queries):
            time.sleep(PACE_SECONDS)


def score(queries, got: dict) -> dict:
    """got: id -> (tool, args or None). Returns counts and the mismatches."""
    tool_ok = full_ok = 0
    per_state: dict[str, list[int]] = {}
    miss = []
    for q in queries:
        tool, args = got[q["id"]]
        t_ok = tool == q["expected_tool"]
        f_ok = t_ok and args_match(q["expected_args"], args)
        tool_ok += t_ok
        full_ok += f_ok
        per_state.setdefault(q["state"], [0, 0])
        per_state[q["state"]][0] += f_ok
        per_state[q["state"]][1] += 1
        if not f_ok:
            miss.append((q["id"], q["message"], q["expected_tool"], q["expected_args"], tool, args))
    return {"tool": tool_ok, "full": full_ok, "per_state": per_state, "miss": miss}


def print_score(title: str, n: int, s: dict) -> None:
    print(f"\n{title}")
    print(f"  tool accuracy : {s['tool']}/{n}")
    print(f"  full accuracy : {s['full']}/{n} (tool and job ids)")
    print("  per state     : " + ", ".join(f"{k}: {v[0]}/{v[1]}" for k, v in sorted(s['per_state'].items())))
    for m in s["miss"]:
        print(f"  miss {m[0]} {m[1]!r}\n       expected {m[2]} {m[3]} | got {m[4]} {m[5]}")


def summarise(queries, states, profile, jobs, results) -> None:
    incomplete = [q["id"] for q in queries if results.get(q["id"], {}).get("status") not in COMPLETE]
    if incomplete:
        print(f"\nINCOMPLETE: {len(incomplete)} of {len(queries)} queries not finished: {incomplete}")
        print("Metrics NOT computed. Rerun the same command to resume.")
        return

    n = len(queries)
    llm_got = {q["id"]: (results[q["id"]]["tool"], results[q["id"]]["args"]) for q in queries}
    base_got = {q["id"]: baseline_route(q["message"], build_session(states[q["state"]], profile, jobs))
                for q in queries}
    print(f"\n=== Routing results ({n} queries) ===")
    print_score("LLM router (with memory)", n, score(queries, llm_got))
    print_score("Baseline keyword router (no LLM, no memory)", n, score(queries, base_got))

    recs = [results[q["id"]] for q in queries]
    failed_first = sum(r["first_attempt_failed"] for r in recs)
    print(f"\nLLM router output quality: first-attempt validation failures {failed_first}/{n}; "
          f"average LLM calls per query {sum(r['attempts'] for r in recs) / n:.2f}")
    for q, r in zip(queries, recs):
        if r["first_attempt_failed"]:
            print(f"  {q['id']} first-attempt problems: {r['first_attempt_problems']}")
    print(f"\nSaved: {OUT_PATH}")


def main() -> None:
    data = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))
    profiles = {p["id"]: CandidateProfile(**p["profile"])
                for p in json.loads(PROFILES_PATH.read_text(encoding="utf-8"))}
    profile = profiles[data["states"]["A"]["profile_id"]]
    jobs = load_jobs()
    results = load_results()
    run_cases(data["queries"], data["states"], profile, jobs, results)
    summarise(data["queries"], data["states"], profile, jobs, results)


if __name__ == "__main__":
    main()