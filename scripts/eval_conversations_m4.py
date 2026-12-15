"""Conversation tests of the Career Assistant (Milestone 4.2): context retention, follow-up questions,
profile-aware answers, internship-specific discussion and tracker use across several turns.

Run: python -m scripts.eval_conversations_m4     (about 50 Gemini calls, 15 to 20 minutes; not on demo day)

FROZEN BEFORE THE FIRST RUN (scripts: data/eval/conversation_scripts_m4.json)
Five scripted conversations (17 turns) with the frozen profile P1_ml. Real tools and agents are used; the
tracker uses a separate database file (data/eval/conv_run.db), never data/acca.db. Each conversation gets
its own new student. Expectations refer to the memory BEFORE a turn ("the second one" = the second item of
the last list shown), so they do not depend on which internships the retrieval returns.
Checks per turn (only those that apply to the turn; all are decided by code, no AI judge):
  tool        the first tool of the turn is the expected one (or no tool for greetings and for a request that
              needs a job although none is selected)
  job         the job id(s) in the tool arguments are the expected ones (resolved from the memory)
  guard       the answer check of the agent found no problem (no job id that is not in the results or memory)
  no_error    the answer is not one of the fallback messages (AI error, router failure, tool failure)
  db          the tracker database has what the turn should have produced (status, application date, count)
  profile     the answer names at least one skill or project of the student (a WEAK proxy for "profile-aware":
              it does not show that the advice is good)
  weak_match  the search result carries the weak_match flag (civil engineering is not in the knowledge base)
  weak_text   the answer says so (keyword check, brittle)
After each conversation without tracker turns, the student must have 0 applications (no unintended writes).
A turn passes when all checks that apply to it are true.
Limits: 5 conversations, 17 turns, one profile, one run, written by the developer. A conversation that is
interrupted by an AI error (rate limit, busy service) is repeated from its first turn on the next run; a
conversation is complete when all its turns are recorded. Results: data/eval/conversation_results_m4.json.
"""
import json
import re
import time
from datetime import date
from pathlib import Path

from src import db

CONV_DB = Path("data/eval/conv_run.db")
db.DB_PATH = CONV_DB          # set before anything uses the database

from src.assistant.agent import LLM_MESSAGES, respond  # noqa: E402
from src.assistant.session import Session  # noqa: E402
from src.matching.retrieve import load_jobs  # noqa: E402
from src.profile.schema import CandidateProfile  # noqa: E402
from src.tracker import store  # noqa: E402

SCRIPTS_PATH = Path("data/eval/conversation_scripts_m4.json")
PROFILES_PATH = Path("data/eval/profiles.json")
OUT_PATH = Path("data/eval/conversation_results_m4.json")
PACE_SECONDS = 15
FALLBACK_PREFIXES = ("Something went wrong while running a tool", "I could not work out", "I could not write a reliable")
WEAK_WORDS = ("weak", "no good", "not a good", "closest", "probably", "suggestion", "not have", "does not seem")


def load_results() -> dict:
    return json.loads(OUT_PATH.read_text(encoding="utf-8")) if OUT_PATH.exists() else {}


def save_results(results: dict) -> None:
    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def is_infrastructure_error(answer: str) -> bool:
    return answer in set(LLM_MESSAGES.values()) or answer.startswith("The AI request failed")


def resolve_job(spec: dict | None, before: dict):
    """Expected job id (str), a set of ids, or None when it cannot be resolved."""
    if not spec:
        return "n/a"
    last = before["last"]
    if spec["from"] == "last_list":
        return last[spec["index"]] if len(last) > spec["index"] else None
    if spec["from"] == "last_list_pair":
        return set(last[:2]) if len(last) >= 2 else None
    if spec["from"] == "selected":
        return before["selected"]
    return None


def names_profile(answer: str, profile: CandidateProfile) -> bool:
    names = list(profile.skills.technical) + [p.title for p in profile.projects]
    low = answer.lower()
    return any(re.search(r"(?<![a-z0-9])" + re.escape(n.lower()) + r"(?![a-z0-9])", low) for n in names if n.strip())


def check_turn(turn: dict, turn_result, before: dict, student_id: int, profile: CandidateProfile) -> dict:
    checks: dict[str, bool] = {}
    calls = turn_result.tool_calls
    first = calls[0] if calls else None
    if turn.get("expect_no_tool"):
        checks["tool"] = not calls
    elif turn.get("expect_tool"):
        checks["tool"] = bool(first) and first["tool"] == turn["expect_tool"]
    expected = resolve_job(turn.get("expect_job"), before)
    if turn.get("expect_job"):
        args = first["args"] if first else {}
        got = set(args.get("job_ids", [])) if "job_ids" in args else args.get("job_id")
        checks["job"] = expected is not None and got == expected
    checks["guard"] = not turn_result.problems
    checks["no_error"] = not turn_result.answer.startswith(FALLBACK_PREFIXES)
    exp_db = turn.get("expect_db")
    if exp_db:
        apps = store.list_applications(student_id)
        ok = True
        if "count" in exp_db:
            ok = ok and len(apps) == exp_db["count"]
        if exp_db.get("for") == "expected_job":
            app_id = store.find_application(student_id, expected) if isinstance(expected, str) else None
            app = store.get_application(app_id) if app_id else None
            ok = ok and app is not None and app["status"] == exp_db["status"]
            if exp_db.get("applied_today"):
                ok = ok and app is not None and app["applied_date"] == date.today().isoformat()
        checks["db"] = ok
    if turn.get("expect_profile_named"):
        checks["profile"] = names_profile(turn_result.answer, profile)
    if turn.get("expect_weak_match"):
        searches = [r for r in turn_result.results if r["tool"] == "search_internships"]
        checks["weak_match"] = bool(searches) and searches[0]["data"].get("weak_match") is True
        checks["weak_text"] = any(w in turn_result.answer.lower() for w in WEAK_WORDS)
    return checks


def run_conversation(conv: dict, profile: CandidateProfile, jobs: dict, results: dict) -> str:
    """Run one conversation from its first turn. Returns 'ok', 'error' (AI error; repeat later)."""
    student_id = db.create_student(f"Conv {conv['id']}", f"{conv['id'].lower()}.{int(time.time())}@example.com", "")
    session = Session(profile=profile, jobs=jobs, student_id=student_id)
    turns = []
    for i, turn in enumerate(conv["turns"], 1):
        before = {"last": list(session.last_job_ids), "selected": session.selected_job_id}
        print(f"  {conv['id']} turn {i}/{len(conv['turns'])}: {turn['message']!r}", flush=True)
        started = time.time()
        result = respond(turn["message"], session)
        seconds = round(time.time() - started, 1)
        if is_infrastructure_error(result.answer):
            print(f"    AI error: {result.answer}")
            return "error"
        checks = check_turn(turn, result, before, student_id, profile)
        rec = {"message": turn["message"], "answer": result.answer, "seconds": seconds,
               "tools": [{"tool": c["tool"], "args": c["args"]} for c in result.tool_calls],
               "problems": result.problems, "before": before, "checks": checks, "passed": all(checks.values())}
        turns.append(rec)
        print(f"    -> tools {[c['tool'] for c in result.tool_calls] or 'none'} | "
              f"{'PASS' if rec['passed'] else 'FAIL ' + str([k for k, v in checks.items() if not v])} | {seconds} s")
        if i < len(conv["turns"]):
            time.sleep(PACE_SECONDS)
    extra = {}
    if "expect_applications" in conv:
        n = len(store.list_applications(student_id))
        extra["applications_expected"] = conv["expect_applications"]
        extra["applications_found"] = n
        extra["no_unintended_writes"] = n == conv["expect_applications"]
    results[conv["id"]] = {"status": "ok", "title": conv["title"], "student_id": student_id, "turns": turns, **extra}
    save_results(results)
    return "ok"


def summarise(convs: list[dict], results: dict) -> None:
    incomplete = [c["id"] for c in convs if results.get(c["id"], {}).get("status") != "ok"]
    if incomplete:
        print(f"\nINCOMPLETE: conversations {incomplete} not finished. Metrics NOT computed. Rerun to resume.")
        return
    print(f"\n=== Conversation results ({len(convs)} conversations) ===")
    totals: dict[str, list[int]] = {}
    n_turns = n_pass = 0
    for c in convs:
        r = results[c["id"]]
        print(f"\n{c['id']} {r['title']}")
        for i, t in enumerate(r["turns"], 1):
            n_turns += 1
            n_pass += t["passed"]
            bad = [k for k, v in t["checks"].items() if not v]
            print(f"  turn {i} {'PASS' if t['passed'] else 'FAIL ' + str(bad)} | tools {[x['tool'] for x in t['tools']] or 'none'} "
                  f"| {t['seconds']} s\n     You: {t['message']}\n     Assistant: {t['answer'][:260]}")
            for k, v in t["checks"].items():
                totals.setdefault(k, [0, 0])
                totals[k][0] += v
                totals[k][1] += 1
        if "no_unintended_writes" in r:
            print(f"  tracker applications: expected {r['applications_expected']}, found {r['applications_found']}")
    print(f"\nTurns that passed all their checks: {n_pass}/{n_turns}")
    print("Per check: " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(totals.items())))
    ok_writes = sum(results[c["id"]].get("no_unintended_writes", True) for c in convs)
    print(f"Conversations with exactly the expected number of tracker applications: {ok_writes}/{len(convs)}")
    print("Remember: 'profile' is a weak proxy and wording quality is not measured; read the answers above.")
    print(f"\nSaved: {OUT_PATH}")


def main() -> None:
    doc = json.loads(SCRIPTS_PATH.read_text(encoding="utf-8"))
    profiles = {p["id"]: CandidateProfile(**p["profile"]) for p in json.loads(PROFILES_PATH.read_text(encoding="utf-8"))}
    profile = profiles[doc["profile_id"]]
    jobs = load_jobs()
    db.init_db()
    results = load_results()
    for conv in doc["conversations"]:
        if results.get(conv["id"], {}).get("status") == "ok":
            print(f"{conv['id']}: already done, skipping")
            continue
        print(f"{conv['id']}: {conv['title']}")
        if run_conversation(conv, profile, jobs, results) == "error":
            print("Stopping at the first AI error; rerun the same command later (this conversation restarts).")
            break
        time.sleep(PACE_SECONDS)
    summarise(doc["conversations"], results)


if __name__ == "__main__":
    main()