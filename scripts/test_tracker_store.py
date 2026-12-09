"""Offline tests for src/tracker/store.py (no LLM).

Run: python -m scripts.test_tracker_store
Uses a temporary database file; the real data/acca.db is never opened.
On Windows the temporary file may stay locked by an unclosed connection;
cleanup errors are ignored (a small leftover file in %TEMP% is harmless).
"""
import gc
import sqlite3
import tempfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from src import db

REAL_DB = db.DB_PATH
tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
db.DB_PATH = Path(tmp_dir.name) / "test_tracker.db"
assert db.DB_PATH != REAL_DB

from src.tracker import store  # noqa: E402
from src.tracker.store import TrackerError  # noqa: E402

results = []


def check(name, condition):
    results.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL"), "-", name)


def raises(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except TrackerError as e:
        return e.problems
    return None


db.init_db()
s1 = db.create_student("Test Student One", "one@example.com", "0000000000")
s2 = db.create_student("Test Student Two", "two@example.com", "0000000000")

job = SimpleNamespace(job_id="JOB_TEST_1", company="DataWorks Pvt Ltd",
                      title="Data Analyst Intern", description="Analyse sales data.",
                      location="Hyderabad")

# --- add ---
a1 = store.add_from_job(s1, job, deadline="2026-12-15", note="Found via matching tab")
app = store.get_application(a1)
check("add_from_job copies job fields",
      app and (app["job_id"], app["company"], app["title"], app["location"])
      == ("JOB_TEST_1", "DataWorks Pvt Ltd", "Data Analyst Intern", "Hyderabad"))
check("default status Saved, interview Not scheduled",
      (app["status"], app["interview_status"]) == ("Saved", "Not scheduled"))
check("deadline stored as text", app["deadline"] == "2026-12-15")
check("created event and note logged",
      [e["kind"] for e in store.list_events(a1)] == ["created", "note"])

dup = raises(store.add_from_job, s1, job)
check("same student + same job rejected", dup and "already in the tracker" in dup[0])
check("find_application finds it", store.find_application(s1, "JOB_TEST_1") == a1)
a_other = store.add_from_job(s2, job)
check("another student can track the same job", a_other != a1)
job_dict = {"job_id": "JOB_TEST_2", "company": "Dict Co", "title": "Backend Intern",
            "description": "APIs.", "location": "Pune", "domain": "Backend"}
a_dict = store.add_from_job(s2, job_dict)
check("add_from_job also accepts a dict from load_jobs()",
      (store.get_application(a_dict)["company"], store.get_application(a_dict)["job_id"])
      == ("Dict Co", "JOB_TEST_2"))

a2 = store.add_application(s1, "Pixel Studio", "UI/UX Intern", status="Planning to apply",
                           deadline=date(2026, 12, 10))
a3 = store.add_application(s1, "Outside Co", "ML Intern")
check("manual entries without job_id allowed (two of them)",
      store.get_application(a2)["job_id"] is None and store.get_application(a3)["job_id"] is None)
check("date object stored as YYYY-MM-DD", store.get_application(a2)["deadline"] == "2026-12-10")

bad = raises(store.add_application, s1, "", "", status="Hired", deadline="15/12/2026")
check("invalid add reports all problems (company, title, status, date)", bad and len(bad) == 4)
check("unknown field rejected", raises(store.add_application, s1, "X", "Y", salary="10k"))
try:
    store.add_application(99999, "X", "Y")
    fk = False
except sqlite3.IntegrityError:
    fk = True
check("unknown student rejected by foreign key", fk)

# --- list ---
check("list_applications returns only this student's rows",
      sorted(a["id"] for a in store.list_applications(s1)) == sorted([a1, a2, a3]))

# --- update ---
up = store.update_application(a1, today=date(2026, 12, 8), status="Applied")
check("status Saved -> Applied sets applied_date to today",
      up["status"] == "Applied" and up["applied_date"] == "2026-12-08")
ev = store.list_events(a1)[-2:]
check("status change logged with old and new status, auto applied_date logged as update",
      (ev[0]["kind"], ev[0]["old_status"], ev[0]["new_status"]) == ("status_change", "Saved", "Applied")
      and ev[1]["kind"] == "update" and "applied_date" in ev[1]["text"])

up = store.update_application(a1, today=date(2026, 12, 20), status="Interview scheduled",
                              interview_status="Scheduled", interview_date="2026-12-18")
check("applied_date not overwritten later", up["applied_date"] == "2026-12-08")
kinds = [e["kind"] for e in store.list_events(a1)][-2:]
check("status change + other changes logged separately", kinds == ["status_change", "update"])

n_events = len(store.list_events(a1))
same = store.update_application(a1, status="Interview scheduled")
check("no real change -> nothing logged", len(store.list_events(a1)) == n_events)

check("invalid update rejected",
      raises(store.update_application, a1, interview_status="Scheduled", interview_date=""))
check("invalid update leaves the row unchanged",
      store.get_application(a1)["interview_date"] == "2026-12-18")
check("update of missing application rejected", raises(store.update_application, 99999, status="Applied"))

up = store.update_application(a3, today=date(2026, 12, 8), status="Applied", applied_date="2026-12-01")
check("user-given applied_date kept", up["applied_date"] == "2026-12-01")
up = store.update_application(a3, follow_up_date="2026-12-12", follow_up_note="Email HR")
check("follow-up stored", (up["follow_up_date"], up["follow_up_note"]) == ("2026-12-12", "Email HR"))
up = store.update_application(a3, follow_up_note="  ")
check("blank text stored as empty (NULL)", up["follow_up_note"] is None)

# --- notes ---
store.add_note(a2, "Ask senior about portfolio review")
check("note added", store.list_events(a2)[-1]["text"] == "Ask senior about portfolio review")
check("empty note rejected", raises(store.add_note, a2, "   "))
check("note on missing application rejected", raises(store.add_note, 99999, "hi"))

# --- documents ---
d1 = store.save_document(a1, "resume", "RESUME VERSION 1")
d2 = store.save_document(a1, "resume", "RESUME VERSION 2")
store.save_document(a1, "cover_letter", "Dear Hiring Manager, ...")
check("every resume version kept", len(store.list_documents(a1, "resume")) == 2)
check("latest resume is version 2", store.latest_document(a1, "resume")["content"] == "RESUME VERSION 2")
check("cover letter saved separately",
      store.latest_document(a1, "cover_letter")["content"].startswith("Dear"))
check("no documents -> None", store.latest_document(a2, "resume") is None)
check("bad document kind rejected", raises(store.save_document, a1, "photo", "x"))
check("empty document rejected", raises(store.save_document, a1, "resume", " "))

# --- save generated documents with an application ---
job3 = {"job_id": "JOB_TEST_3", "company": "Docs Co", "title": "Writer Intern",
        "description": "Write.", "location": "Delhi"}
app_a, created_a = store.save_application_documents(s1, job3, "RESUME A", "LETTER A")
check("documents saved for a new application: created, status Planning to apply",
      created_a and store.get_application(app_a)["status"] == "Planning to apply"
      and store.latest_document(app_a, "resume")["content"] == "RESUME A"
      and store.latest_document(app_a, "cover_letter")["content"] == "LETTER A")
store.update_application(app_a, status="Applied")
app_b, created_b = store.save_application_documents(s1, job3, "RESUME B", "LETTER B")
check("second save reuses the application, keeps its status, adds a version",
      app_b == app_a and not created_b and store.get_application(app_a)["status"] == "Applied"
      and len(store.list_documents(app_a, "resume")) == 2
      and store.latest_document(app_a, "resume")["content"] == "RESUME B")
n_before = len(store.list_applications(s2))
job4 = {"job_id": "JOB_TEST_4", "company": "Empty Co", "title": "Intern"}
bad_docs = raises(store.save_application_documents, s2, job4, "RESUME", "  ")
check("empty cover letter rejected and no application created",
      bad_docs and len(store.list_applications(s2)) == n_before)

# --- delete ---
check("delete returns True", store.delete_application(a1) is True)
check("deleted application gone", store.get_application(a1) is None)
check("its events and documents deleted too",
      store.list_events(a1) == [] and store.list_documents(a1) == [])
check("delete of missing application returns False", store.delete_application(a1) is False)
check("real database path was never used", db.DB_PATH != REAL_DB)

passed = sum(ok for _, ok in results)
print(f"\n{passed}/{len(results)} passed")

gc.collect()  # free unclosed connections before deleting the temporary folder
tmp_dir.cleanup()