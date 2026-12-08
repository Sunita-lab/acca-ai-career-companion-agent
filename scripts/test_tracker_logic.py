"""Offline tests for src/tracker/logic.py (no database, no LLM).

Run: python -m scripts.test_tracker_logic
All dates are fixed (today = 2026-12-08), so the result does not depend on
the real date.
"""
from datetime import date

from src.tracker.logic import (
    STATUSES, dashboard, filter_apps, is_active, parse_date,
    reminder_level, reminders, validate_application,
)

TODAY = date(2026, 12, 8)
results = []


def check(name, condition):
    results.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL"), "-", name)


def app(id, **kw):
    base = {"id": id, "company": f"Company {id}", "title": f"Intern {id}",
            "status": "Saved", "interview_status": "Not scheduled",
            "updated_at": "2026-12-08T10:00:00"}
    base.update(kw)
    return base


# --- statuses and validation ---
check("10 status stages", len(STATUSES) == 10)
check("valid application has no problems",
      validate_application(app(1, deadline="2026-12-20")) == [])
check("missing company and title reported",
      len(validate_application(app(1, company=" ", title=""))) == 2)
check("unknown status reported",
      any("Unknown status" in p for p in validate_application(app(1, status="Hired"))))
check("bad date reported",
      any("deadline" in p for p in validate_application(app(1, deadline="20-12-2026"))))
check("scheduled interview needs a date",
      any("interview date" in p for p in
          validate_application(app(1, interview_status="Scheduled"))))
check("parse_date: empty -> None, datetime text -> date",
      parse_date("") is None and parse_date("2026-12-08T10:00:00") == TODAY)

# --- reminder levels ---
check("levels 0->1, 1->1, 2->3, 3->3, 5->7, 7->7, 8->None",
      [reminder_level(d) for d in (0, 1, 2, 3, 5, 7, 8)] == [1, 1, 3, 3, 7, 7, None])

# --- reminders ---
apps = [
    app(1, deadline="2026-12-09"),                                   # deadline tomorrow
    app(2, status="Planning to apply", deadline="2026-12-10"),       # in 2 days
    app(3, deadline="2026-12-14"),                                   # in 6 days
    app(4, deadline="2026-12-20"),                                   # 12 days: no reminder
    app(5, deadline="2026-12-05"),                                   # overdue
    app(6, status="Applied", deadline="2026-12-09"),                 # applied: no deadline reminder
    app(7, status="Interview scheduled", interview_status="Scheduled",
        interview_date="2026-12-08"),                                # interview today
    app(8, status="Interview scheduled", interview_status="Scheduled",
        interview_date="2026-12-06"),                                # interview date passed
    app(9, status="Applied", follow_up_date="2026-12-08",
        follow_up_note="email HR"),                                  # follow-up due
    app(10, status="Applied", updated_at="2026-11-20T09:00:00"),     # 18 days idle
    app(11, status="Application under review", updated_at="2026-11-30"),  # 8 days: not stale
    app(12, status="Rejected", deadline="2026-12-09",
        interview_status="Scheduled", interview_date="2026-12-09"),  # final: ignored
]
rems = reminders(apps, TODAY)
by_id = {}
for r in rems:
    by_id.setdefault(r.application_id, []).append(r)

check("deadline tomorrow -> level 1",
      [(r.kind, r.level) for r in by_id.get(1, [])] == [("deadline", 1)])
check("deadline in 2 days -> level 3",
      [(r.kind, r.level) for r in by_id.get(2, [])] == [("deadline", 3)])
check("deadline in 6 days -> level 7",
      [(r.kind, r.level) for r in by_id.get(3, [])] == [("deadline", 7)])
check("deadline in 12 days -> no reminder", 4 not in by_id)
check("past deadline, not applied -> overdue",
      [r.kind for r in by_id.get(5, [])] == ["overdue_deadline"])
check("already applied -> no deadline reminder", 6 not in by_id)
check("interview today -> level 1 with 'today'",
      by_id.get(7) and by_id[7][0].kind == "interview" and by_id[7][0].level == 1
      and "today" in by_id[7][0].message)
check("interview date passed but still Scheduled -> update reminder",
      [r.kind for r in by_id.get(8, [])] == ["interview_passed"])
check("follow-up due, note in message",
      by_id.get(9) and by_id[9][0].kind == "follow_up" and "email HR" in by_id[9][0].message)
check("18 days without update -> stale", [r.kind for r in by_id.get(10, [])] == ["stale"])
check("8 days without update -> not stale", 11 not in by_id)
check("final status -> no reminders", 12 not in by_id)
check("most urgent first (overdue before today's interview)",
      rems[0].application_id == 5 and rems[0].kind == "overdue_deadline")

# --- dashboard ---
d = dashboard(apps, TODAY)
check("dashboard total 12, active 11, completed 1",
      (d["total"], d["active"], d["completed"]) == (12, 11, 1))
check("dashboard upcoming deadlines 3, overdue 1",
      (d["upcoming_deadlines"], d["overdue_deadlines"]) == (3, 1))
check("dashboard interviews scheduled 1 (today; past one and rejected one not counted)",
      d["interviews_scheduled"] == 1)
check("dashboard offers 0, rejected 1",
      (d["offers"], d["rejected"]) == (0, 1))
check("empty tracker -> all zeros", all(v == 0 for v in dashboard([], TODAY).values()))

# --- filters ---
fa = [
    app(1, company="DataWorks Pvt Ltd", title="Data Analyst Intern",
        status="Applied", applied_date="2026-12-01", deadline="2026-12-15"),
    app(2, company="Pixel Studio", title="UI/UX Design Intern",
        status="Saved", deadline="2026-12-10"),
    app(3, company="dataworks pvt ltd", title="ML Intern",
        status="Offer received", applied_date="2026-11-20"),
]
ids = lambda xs: [a["id"] for a in xs]
check("company filter is case-insensitive and partial",
      ids(filter_apps(fa, company="DATAworks")) == [1, 3])
check("role filter", ids(filter_apps(fa, role="intern")) == [1, 2, 3]
      and ids(filter_apps(fa, role="design")) == [2])
check("status filter", ids(filter_apps(fa, statuses=["Saved", "Applied"])) == [1, 2])
check("active / completed filter",
      ids(filter_apps(fa, active=True)) == [1, 2] and ids(filter_apps(fa, active=False)) == [3])
check("deadline range (missing deadline excluded)",
      ids(filter_apps(fa, deadline_from=date(2026, 12, 12))) == [1])
check("application date range",
      ids(filter_apps(fa, applied_from=date(2026, 11, 25), applied_to=date(2026, 12, 5))) == [1])
check("is_active", is_active(fa[0]) and not is_active(fa[2]))

passed = sum(ok for _, ok in results)
print(f"\n{passed}/{len(results)} passed")