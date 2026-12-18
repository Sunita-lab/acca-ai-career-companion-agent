"""Offline checks for saved matching results (no AI calls, temporary database).

Run from the project root:  python -m scripts.test_match_store
"""
import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("GEMINI_API_KEY", "offline-test")
os.environ["DEMO_PASSWORD"] = "offline-pass-1"

from src import auth, db  # noqa: E402

REAL_DB = db.DB_PATH
db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "test.db"
db.init_db()

from src.matching import store  # noqa: E402
from src.matching.retrieve import load_jobs  # noqa: E402
from src.matching.score import MatchResult  # noqa: E402
from src.seed import seed_demo_users  # noqa: E402

CHECKS = []


def check(name, ok):
    CHECKS.append(bool(ok))
    print(("OK   " if ok else "FAIL ") + name)


def fake_results(scores):
    jobs = list(load_jobs().values())[:len(scores)]
    return [{"job": {**j, "retrieval_score": 0.7},
             "match": MatchResult(job_id=j["job_id"], score=s, matched_skills=["Python"],
                                  missing_skills=["SQL"], reasoning="A reasoning text that is long enough.")}
            for j, s in zip(jobs, scores)]


seed_demo_users()
one, two = auth.login("demo1@example.com", "offline-pass-1"), auth.login("demo2@example.com", "offline-pass-1")
pj1 = db.get_profile(one["student_id"])["profile_json"]

check("nothing saved yet: load_latest returns None", store.load_latest(one["student_id"]) is None)

store.save_run(one["student_id"], pj1, fake_results([75, 63]))
got = store.load_latest(one["student_id"])
check("saved run comes back with the same scores and job ids",
      [(r["job"]["job_id"], r["match"].score) for r in got["results"]]
      == [(r["job"]["job_id"], r["match"].score) for r in fake_results([75, 63])])
check("loaded matches are MatchResult objects and keep the retrieval score",
      isinstance(got["results"][0]["match"], MatchResult) and got["results"][0]["job"]["retrieval_score"] == 0.7)

store.save_run(one["student_id"], pj1, fake_results([67, 60]))
latest = store.load_latest(one["student_id"])
check("the latest of two runs is returned, both runs are kept",
      latest["results"][0]["match"].score == 67 and store.count_runs(one["student_id"]) == 2)
check("another student has no saved run", store.load_latest(two["student_id"]) is None)
check("the profile fingerprint is stable and changes when the profile changes",
      store.fingerprint(pj1) == latest["fingerprint"]
      and store.fingerprint(pj1 + " ") != latest["fingerprint"])

with db.get_conn() as conn:
    conn.execute("INSERT INTO match_runs (student_id, created_at, profile_fingerprint, results_json) "
                 "VALUES (?, '2026-01-01T00:00:00+00:00', 'x', 'not json')", (two["student_id"],))
check("a damaged row is ignored instead of crashing", store.load_latest(two["student_id"]) is None)

# App level (headless Streamlit): saved scores appear in a brand new session
from streamlit.testing.v1 import AppTest  # noqa: E402


def new_session(user):
    at = AppTest.from_file(str(ROOT / "app" / "main.py"), default_timeout=60)
    at.session_state["user"] = user
    return at.run()


at = new_session(one)
check("new session: Home shows 'Opportunities explored' as done",
      any("is-done" in m.value and "Opportunities explored" in m.value for m in at.markdown))
at.sidebar.radio[0].set_value("🎯 Opportunity Crafter").run()
check("new session: Opportunity Crafter shows the saved list with the time and a Refresh button",
      not at.exception and any("Scored on" in c.value for c in at.caption)
      and "🔄 Refresh scores" in [b.label for b in at.button])

at2 = new_session(two)
at2.sidebar.radio[0].set_value("🎯 Opportunity Crafter").run()
check("a student without a saved run sees the normal Find button",
      not at2.exception and "✨ Find my opportunities" in [b.label for b in at2.button])

import src.matching.agent as agent  # noqa: E402
agent.match_profile = lambda profile, k=10, workers=3: fake_results([50, 40])
btn = [b for b in at2.button if b.label == "✨ Find my opportunities"][0]
btn.click().run()
check("pressing Find saves the run to the database", not at2.exception and store.count_runs(two["student_id"]) == 2)

new_resume = db.save_resume(one["student_id"], "new.pdf", "", "new resume text")
db.save_profile(one["student_id"], new_resume, pj1.replace("}", " }", 1))
at = new_session(one)
at.sidebar.radio[0].set_value("🎯 Opportunity Crafter").run()
check("a changed profile shows the 'profile changed' warning",
      any("profile changed" in w.value for w in at.warning))

check("the real database path was never used", db.DB_PATH != REAL_DB)
print(f"\n{sum(CHECKS)}/{len(CHECKS)} checks OK")