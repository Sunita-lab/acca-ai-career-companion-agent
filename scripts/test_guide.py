"""Offline tests for app/guide.py (the progress checklist). Temporary database, no API calls.

Run: python -m scripts.test_guide
"""
import gc
import tempfile
from pathlib import Path

from src import db

REAL_DB = db.DB_PATH
tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
db.DB_PATH = Path(tmp_dir.name) / "test_guide.db"
assert db.DB_PATH != REAL_DB

from app.guide import TAB_GUIDES, progress  # noqa: E402
from src.profile.schema import CandidateProfile  # noqa: E402
from src.tracker import store  # noqa: E402

results = []


def check(name, ok):
    results.append(bool(ok))
    print(f"{'OK  ' if ok else 'FAIL'} {name}")


db.init_db()
sid = db.create_student("Test Student", "t@example.com", "")
items, step = progress(sid, has_matches=False)
check("new student: nothing done, next step is the resume upload", not any(i["done"] for i in items) and "Profile Crafter" in step)
rid = db.save_resume(sid, "r.pdf", "r.pdf", "text")
db.save_profile(sid, rid, CandidateProfile(name="Test Student").model_dump_json())
items, step = progress(sid, has_matches=False)
check("profile saved: first item done, next step is matching", items[0]["done"] and "Opportunity Crafter" in step)
items, step = progress(sid, has_matches=True)
check("matches found: second item done, next step is the resume tab", items[1]["done"] and "Resume Crafter" in step)
job = {"job_id": "JOB-001", "company": "Acme", "title": "ML Intern", "description": "d", "location": "R"}
store.add_from_job(sid, job)
items, step = progress(sid, has_matches=True)
check("an application without documents: tracked count shown, resume item still open",
      items[3]["done"] and items[3]["label"].endswith("(1)") and not items[2]["done"] and "Resume Crafter" in step)
store.save_application_documents(sid, job, "RESUME", "LETTER")
items, step = progress(sid, has_matches=True)
check("documents saved: all done, next step is the tracker", all(i["done"] for i in items) and "Application Tracker" in step)
other = db.create_student("Other", "o@example.com", "")
items, step = progress(other, has_matches=False)
check("another student's progress is separate", not any(i["done"] for i in items))
check("every tab has a guide text", set(TAB_GUIDES) == {"profile", "match", "gap", "interview", "resume", "chat", "tracker"}
      and all(len(v) > 20 for v in TAB_GUIDES.values()))
check("real database path was never used", db.DB_PATH != REAL_DB)
print(f"\n{sum(results)}/{len(results)} checks OK")
gc.collect()
tmp_dir.cleanup()