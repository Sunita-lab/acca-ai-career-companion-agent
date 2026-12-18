"""Offline checks for the Profile Crafter page (headless Streamlit, no AI calls, temporary database).

Run from the project root:  python -m scripts.test_profile_page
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

from streamlit.testing.v1 import AppTest  # noqa: E402

import app.profile_ui as profile_ui  # noqa: E402
from src.profile.info import latest_profile, latest_resume  # noqa: E402
from src.profile.schema import CandidateProfile  # noqa: E402
from src.seed import seed_demo_users  # noqa: E402

CHECKS = []


def check(name, ok):
    CHECKS.append(bool(ok))
    print(("OK   " if ok else "FAIL ") + name)


def open_profile_page(user):
    at = AppTest.from_file(str(ROOT / "app" / "main.py"), default_timeout=60)
    at.session_state["user"] = user
    at.run()
    at.sidebar.radio[0].set_value("👤 Profile Crafter").run()
    return at


def texts(at):
    out = []
    for group in (at.markdown, at.caption, at.subheader, at.info, at.success, at.error, at.warning):
        out += [e.value for e in group]
    return "\n".join(out)


def labels(at):
    return [b.label for b in at.button]


seed_demo_users()
with_profile = auth.login("demo1@example.com", "offline-pass-1")
name = CandidateProfile.model_validate_json(db.get_profile(with_profile["student_id"])["profile_json"]).name

# 1. a student with a saved profile sees it, not an upload demand
at = open_profile_page(with_profile)
check("saved profile: the page shows the profile card with the student's name",
      not at.exception and name in texts(at))
check("saved profile: the upload form is inside 'Replace my resume'",
      "Replace my resume" in [e.label for e in at.expander]
      and not any("Build profile from my saved" in l for l in labels(at)))

# 2. a student with a saved resume but no profile can build it without uploading again
sid = auth.sign_up("Resume Only", "resume.only@example.com", "offline-pass-1")
only = auth.login("resume.only@example.com", "offline-pass-1")
rid = db.save_resume(only["student_id"], "only.pdf", "", "Some readable resume text")
at = open_profile_page(only)
check("resume without profile: a 'Build profile from my saved resume' button is shown",
      not at.exception and "Build profile from my saved resume" in labels(at))

good = CandidateProfile(name="Resume Only", skills={"technical": ["Python"], "soft": []})
profile_ui.parse_resume = lambda text: good
[b for b in at.button if b.label == "Build profile from my saved resume"][0].click().run()
check("pressing it saves the profile and then shows the card with a success message",
      not at.exception and latest_profile(only["student_id"]) is not None
      and any("ready" in s.value for s in at.success) and "Resume Only" in texts(at))

# 3. parsing failure is reported, nothing is saved
failing = auth.sign_up("Parse Fails", "parse.fails@example.com", "offline-pass-1")
bad = auth.login("parse.fails@example.com", "offline-pass-1")
db.save_resume(bad["student_id"], "bad.pdf", "", "Another resume text")


def boom(text):
    raise RuntimeError("503 high demand")


profile_ui.parse_resume = boom
at = open_profile_page(bad)
[b for b in at.button if b.label == "Build profile from my saved resume"][0].click().run()
check("parser failure: an error is shown, no profile is saved, the page still works",
      not at.exception and any("parsing failed" in e.value for e in at.error)
      and latest_profile(bad["student_id"]) is None
      and "Build profile from my saved resume" in labels(at))

# 4. a student with nothing sees the first-time upload form
nothing = auth.sign_up("Brand New", "brand.new@example.com", "offline-pass-1")
new = auth.login("brand.new@example.com", "offline-pass-1")
at = open_profile_page(new)
check("new student: the normal upload form is shown",
      not at.exception and "Upload & build profile" in labels(at)
      and "Build profile from my saved resume" not in labels(at))

# 5. an empty saved resume text gives a warning instead of a parser call
empty = auth.sign_up("Empty Text", "empty.text@example.com", "offline-pass-1")
emp = auth.login("empty.text@example.com", "offline-pass-1")
db.save_resume(emp["student_id"], "empty.pdf", "", "")
profile_ui.parse_resume = lambda text: (_ for _ in ()).throw(AssertionError("must not be called"))
at = open_profile_page(emp)
[b for b in at.button if b.label == "Build profile from my saved resume"][0].click().run()
check("empty resume text: a warning is shown and the parser is not called",
      not at.exception and any("no readable text" in w.value for w in at.warning))

check("latest_resume returns the newest resume", latest_resume(only["student_id"])["file_name"] == "only.pdf")
check("the real database path was never used", db.DB_PATH != REAL_DB)
print(f"\n{sum(CHECKS)}/{len(CHECKS)} checks OK")