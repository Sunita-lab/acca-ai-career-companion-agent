"""Offline tests for the four tracker tools of the Career Assistant (no LLM, temporary database).

Run: python -m scripts.test_tracker_tools
The real data/acca.db is never opened.
"""
import tempfile
from datetime import date, timedelta
from pathlib import Path

from src import db

REAL_DB = db.DB_PATH
tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
db.DB_PATH = Path(tmp_dir.name) / "test_tracker_tools.db"
assert db.DB_PATH != REAL_DB

import src.assistant.tools as tools  # noqa: E402
from src.assistant.session import Session  # noqa: E402
from src.profile.schema import CandidateProfile, Education, Project, Skills  # noqa: E402
from src.tracker import store  # noqa: E402

results = []


def check(name, ok):
    results.append(bool(ok))
    print(f"{'OK  ' if ok else 'FAIL'} {name}")


profile = CandidateProfile(
    name="Test Student",
    education=[Education(degree="B.Tech CSE", institution="Test University", year="2027")],
    skills=Skills(technical=["Python"]),
    projects=[Project(title="Sentiment Classifier", technologies=["Python"])],
)


def mk(job_id, title, company="Acme"):
    return {"job_id": job_id, "title": title, "company": company, "location": "Remote", "domain": "ML/AI",
            "description": "Do useful work.", "responsibilities": ["Train models."],
            "required_skills": ["Python"], "preferred_skills": []}


JOBS = {"JOB-001": mk("JOB-001", "ML Intern"), "JOB-002": mk("JOB-002", "Data Intern", "Beta Ltd"),
        "JOB-003": mk("JOB-003", "Web Intern", "Gamma Inc")}

db.init_db()
sid = db.create_student("Test Student", "ts@example.com", "0")


def session(student_id=sid):
    return Session(profile=profile, jobs=JOBS, student_id=student_id)


def v(name, args, s=None):
    return tools.validate_tool_call(name, args, s or session())


print("--- specs")
check("12 tools: the 8 old ones plus 4 tracker tools",
      len(tools.TOOL_SPECS) == 12 and tools.TRACKER_TOOLS <= set(tools.TOOL_SPECS))
check("there is no tool that deletes anything", not any("delete" in n or "remove" in n for n in tools.TOOL_SPECS))
check("status names appear in the track_internship description", "Planning to apply" in tools.TOOL_SPECS["track_internship"])

print("\n--- validation")
check("track: job id is normalised", v("track_internship", {"job_id": " job-001 "}) == ([], {"job_id": "JOB-001"}))
check("track: status is written in its proper form",
      v("track_internship", {"job_id": "JOB-001", "status": "planning to apply"})[1]["status"] == "Planning to apply")
check("track: unknown status is rejected", bool(v("track_internship", {"job_id": "JOB-001", "status": "Hired"})[0]))
check("track: wrong date format is rejected", bool(v("track_internship", {"job_id": "JOB-001", "deadline": "15 Dec 2026"})[0]))
check("track: impossible date is rejected", bool(v("track_internship", {"job_id": "JOB-001", "deadline": "2026-02-31"})[0]))
check("track: valid date is kept", v("track_internship", {"job_id": "JOB-001", "deadline": "2026-12-20"})[1]["deadline"] == "2026-12-20")
check("track: unknown job is rejected", bool(v("track_internship", {"job_id": "JOB-999"})[0]))
check("track: no job and none selected is rejected", bool(v("track_internship", {})[0]))
s2 = session(); s2.selected_job_id = "JOB-002"
check("track: falls back to the selected job", v("track_internship", {}, s2) == ([], {"job_id": "JOB-002"}))
check("track: arguments that belong to other tools are ignored",
      v("track_internship", {"job_id": "JOB-001", "interview_date": "2026-12-20"}) == ([], {"job_id": "JOB-001"}))
check("track: a very long note is rejected", bool(v("track_internship", {"job_id": "JOB-001", "note": "x" * 400})[0]))
check("update: needs at least one change", bool(v("update_application", {"job_id": "JOB-001"})[0]))
check("update: status + date + interview status accepted",
      v("update_application", {"job_id": "JOB-001", "status": "applied", "interview_date": "2026-12-15",
                               "interview_status": "scheduled"})[1]
      == {"job_id": "JOB-001", "status": "Applied", "interview_date": "2026-12-15", "interview_status": "Scheduled"})
check("update: a note alone is a valid change", v("update_application", {"job_id": "JOB-001", "note": "Call next week"})[0] == [])
check("update: bad interview status is rejected", bool(v("update_application", {"job_id": "JOB-001", "interview_status": "Maybe"})[0]))
check("list: status filter is validated", bool(v("list_applications", {"status": "Hired"})[0]))
check("list: active_only accepts true as text", v("list_applications", {"active_only": "true"}) == ([], {"active_only": True}))
check("list: active_only rejects other values", bool(v("list_applications", {"active_only": "maybe"})[0]))
check("reminders: no arguments needed", v("upcoming_reminders", {}) == ([], {}))
check("old tools are still validated as before", v("job_details", {"job_id": "job-003"})[1] == {"job_id": "JOB-003"})

print("\n--- running the tools")
r = tools.run_tool("list_applications", {}, session(None))
check("no student selected: a friendly error, no crash", r["data"]["ok"] is False and "no student" in r["data"]["error"])

s = session()
tomorrow = (date.today() + timedelta(days=1)).isoformat()
r = tools.run_tool("track_internship", {"job_id": "JOB-001", "deadline": tomorrow, "note": "From chat"}, s)
d = r["data"]
check("track adds the internship with status Saved",
      d["ok"] and d["action"] == "added" and d["application"]["status"] == "Saved"
      and d["application"]["company"] == "Acme" and d["application"]["deadline"] == tomorrow)
check("track selects the job in memory", s.selected_job_id == "JOB-001")
check("the application is really in the database", len(store.list_applications(sid)) == 1)
d = tools.run_tool("track_internship", {"job_id": "JOB-001"}, s)["data"]
check("track twice: error says it is already there, nothing added",
      d["ok"] is False and "already" in d["error"] and len(store.list_applications(sid)) == 1)
d = tools.run_tool("track_internship", {"job_id": "JOB-002", "status": "Planning to apply"}, s)["data"]
check("track with a given status", d["ok"] and d["application"]["status"] == "Planning to apply")

d = tools.run_tool("update_application", {"job_id": "JOB-003", "status": "Applied"}, s)["data"]
check("update of an internship that is not tracked: error, nothing created",
      d["ok"] is False and "not in the tracker" in d["error"] and len(store.list_applications(sid)) == 2)
d = tools.run_tool("update_application", {"job_id": "JOB-001", "status": "Applied"}, s)["data"]
check("update status: changed shows old and new value, application date set automatically",
      d["ok"] and d["changed"]["status"] == ["Saved", "Applied"] and d["application"]["applied_date"] == date.today().isoformat())
d = tools.run_tool("update_application", {"job_id": "JOB-001", "interview_date": "2026-12-30"}, s)["data"]
check("an interview date alone sets the interview status to Scheduled",
      d["ok"] and d["application"]["interview_status"] == "Scheduled" and d["application"]["interview_date"] == "2026-12-30")
d = tools.run_tool("update_application", {"job_id": "JOB-001", "note": "Recruiter will call next week"}, s)["data"]
events = store.list_events(store.find_application(sid, "JOB-001"))
check("a note alone is saved in the history", d["ok"] and d["note_added"] and events[-1]["text"] == "Recruiter will call next week")
d = tools.run_tool("update_application", {"job_id": "JOB-002", "interview_status": "Scheduled"}, s)["data"]
after = store.get_application(store.find_application(sid, "JOB-002"))
check("Scheduled without a date is refused and nothing changes",
      d["ok"] is False and after["interview_status"] == "Not scheduled")

d = tools.run_tool("list_applications", {}, s)["data"]
check("list shows all applications and the dashboard", d["ok"] and d["count"] == 2 and d["dashboard"]["total"] == 2)
check("list stores the job ids in memory (\"the second one\" works)", set(s.last_job_ids) == {"JOB-001", "JOB-002"})
d = tools.run_tool("list_applications", {"status": "Applied"}, s)["data"]
check("list filtered by status", d["count"] == 1 and d["applications"][0]["job_id"] == "JOB-001")
tools.run_tool("update_application", {"job_id": "JOB-002", "status": "Rejected"}, s)
d = tools.run_tool("list_applications", {"active_only": True}, s)["data"]
check("list active only leaves out the rejected one", d["count"] == 1)
d = tools.run_tool("list_applications", {"active_only": False}, s)["data"]
check("list completed only shows the rejected one", d["count"] == 1 and d["applications"][0]["status"] == "Rejected")

store.add_application(sid, "Soon Co", "Deadline Intern", status="Planning to apply", deadline=tomorrow)
d = tools.run_tool("upcoming_reminders", {}, s)["data"]
kinds = {(x["kind"], x["level"]) for x in d["reminders"]}
check("reminders include a deadline tomorrow at level 1", ("deadline", 1) in kinds)
check("reminders carry the dashboard counts", d["dashboard"]["total"] == 3 and d["today"] == date.today().isoformat())

import json  # noqa: E402
c = tools.compact_for_llm(tools.run_tool("upcoming_reminders", {}, s))
check("tracker results can be turned into JSON for the answer step (no date objects)", bool(json.dumps(c)))
check("other students' trackers are not touched",
      len(store.list_applications(db.create_student("Other", "o@example.com", "0"))) == 0)
check("real database path was never used", db.DB_PATH != REAL_DB)

print(f"\n{sum(results)}/{len(results)} checks OK")
import gc  # noqa: E402
gc.collect()
tmp_dir.cleanup()