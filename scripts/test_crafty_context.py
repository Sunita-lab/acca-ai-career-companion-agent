"""Offline checks: Crafty knows the list and the target internship that the student sees in other pages.

No AI calls, temporary database. Run from the project root:  python -m scripts.test_crafty_context
"""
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

from streamlit.testing.v1 import AppTest  # noqa: E402

from src.matching import store  # noqa: E402
from src.matching.retrieve import load_jobs  # noqa: E402
from src.matching.score import MatchResult  # noqa: E402
from src.seed import seed_demo_users  # noqa: E402

CHECKS = []


def check(name, ok):
    CHECKS.append(bool(ok))
    print(("OK   " if ok else "FAIL ") + name)


seed_demo_users()
user = auth.login("demo1@example.com", "offline-pass-1")
jobs = list(load_jobs().values())[:3]
results = [{"job": {**j, "retrieval_score": 0.7},
            "match": MatchResult(job_id=j["job_id"], score=80 - i, matched_skills=["Python"],
                                 missing_skills=["SQL"], reasoning="A reasoning text that is long enough.")}
           for i, j in enumerate(jobs)]
ids = [j["job_id"] for j in jobs]
store.save_run(user["student_id"], db.get_profile(user["student_id"])["profile_json"], results)


def page(at, label):
    at.sidebar.radio[0].set_value(label).run()
    return at


at = AppTest.from_file(str(ROOT / "app" / "main.py"), default_timeout=60)
at.session_state["user"] = user
at.run()
page(at, "✨ Crafty")
session = at.session_state["as_chat"]["session"]
check("Crafty page: no exception", not at.exception)
check("Crafty gets the Opportunity Crafter list as 'the last list shown', in the same order",
      session.last_job_ids == ids)
check("no target chosen yet in any page: Crafty has no selected job (nothing is guessed)",
      session.selected_job_id is None)

page(at, "🌱 Skill Crafter")
sel = [s for s in at.selectbox if s.key == "sg_job"][0]
sel.set_value(ids[2]).run()
page(at, "✨ Crafty")
session = at.session_state["as_chat"]["session"]
check("a different target chosen in Skill Crafter reaches Crafty", session.selected_job_id == ids[2])

session.selected_job_id = ids[1]
session.last_job_ids = [ids[1]]
page(at, "🏠 Home")
page(at, "✨ Crafty")
session = at.session_state["as_chat"]["session"]
check("what Crafty itself selected or listed is not overwritten when nothing changed",
      session.selected_job_id == ids[1] and session.last_job_ids == [ids[1]])

check("the real database path was never used", db.DB_PATH != REAL_DB)
print(f"\n{sum(CHECKS)}/{len(CHECKS)} checks OK")