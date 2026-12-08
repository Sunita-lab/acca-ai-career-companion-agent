"""Pure-code core of the application tracker.

No database and no LLM: every function takes plain dicts (one per application)
and an explicit `today`, so it can be tested offline with fixed dates.

Application dict keys used here: id, company, title, status, applied_date,
deadline, interview_date, interview_status, follow_up_date, updated_at.
Dates are 'YYYY-MM-DD' strings (or empty / None); updated_at may be a full
ISO datetime, only its date part is used.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

STATUSES = [
    "Saved",
    "Planning to apply",
    "Applied",
    "Application under review",
    "Shortlisted",
    "Interview scheduled",
    "Interview completed",
    "Offer received",
    "Rejected",
    "Withdrawn",
]
FINAL_STATUSES = {"Offer received", "Rejected", "Withdrawn"}
NOT_APPLIED_STATUSES = {"Saved", "Planning to apply"}
WAITING_STATUSES = {"Applied", "Application under review"}

INTERVIEW_STATUSES = ["Not scheduled", "Scheduled", "Completed", "Cancelled"]

# Reminder levels in days: a deadline or interview 5 days away is level 7,
# 2 days away is level 3, today or tomorrow is level 1.
REMINDER_LEVELS = (1, 3, 7)
STALE_DAYS = 14  # Applied / under review with no update for this long

# Order of reminder kinds when two reminders fall on the same day.
KIND_ORDER = {
    "overdue_deadline": 0,
    "interview_passed": 1,
    "interview": 2,
    "deadline": 3,
    "follow_up": 4,
    "stale": 5,
}


def parse_date(value) -> date | None:
    """'YYYY-MM-DD' (or a longer ISO datetime) -> date; empty -> None.

    Raises ValueError for text that is not a valid date.
    """
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    return date.fromisoformat(text[:10])


def is_active(app: dict) -> bool:
    return app.get("status") not in FINAL_STATUSES


def validate_application(app: dict) -> list[str]:
    """Return a list of problems; an empty list means the fields are valid."""
    problems = []
    if not str(app.get("company") or "").strip():
        problems.append("Company name is required.")
    if not str(app.get("title") or "").strip():
        problems.append("Internship title is required.")
    if app.get("status") not in STATUSES:
        problems.append(f"Unknown status: {app.get('status')!r}.")
    interview_status = app.get("interview_status") or "Not scheduled"
    if interview_status not in INTERVIEW_STATUSES:
        problems.append(f"Unknown interview status: {interview_status!r}.")
    for field in ("applied_date", "deadline", "interview_date", "follow_up_date"):
        try:
            parse_date(app.get(field))
        except ValueError:
            problems.append(f"{field} must be a date in YYYY-MM-DD format.")
    if interview_status == "Scheduled" and not app.get("interview_date"):
        problems.append("A scheduled interview needs an interview date.")
    return problems


def reminder_level(days_left: int) -> int | None:
    """Smallest level (1, 3, 7) that covers days_left; None if further away."""
    for level in REMINDER_LEVELS:
        if 0 <= days_left <= level:
            return level
    return None


@dataclass
class Reminder:
    application_id: int | None
    kind: str          # see KIND_ORDER
    due: date | None
    days_left: int | None
    level: int | None  # 1, 3 or 7 for deadline and interview reminders
    message: str


def _label(app: dict) -> str:
    return f"{app.get('title', '')} at {app.get('company', '')}"


def _when(days_left: int) -> str:
    if days_left == 0:
        return "today"
    if days_left == 1:
        return "tomorrow"
    return f"in {days_left} days"


def reminders(apps: list[dict], today: date) -> list[Reminder]:
    """Reminders for active applications, most urgent first."""
    out: list[Reminder] = []
    for app in apps:
        if not is_active(app):
            continue
        app_id = app.get("id")
        label = _label(app)
        status = app.get("status")

        deadline = parse_date(app.get("deadline"))
        if deadline and status in NOT_APPLIED_STATUSES:
            days = (deadline - today).days
            if days < 0:
                out.append(Reminder(app_id, "overdue_deadline", deadline, days, None,
                                    f"Deadline passed {-days} day(s) ago and not applied: {label}."))
            else:
                level = reminder_level(days)
                if level:
                    out.append(Reminder(app_id, "deadline", deadline, days, level,
                                        f"Application deadline {_when(days)}: {label}."))

        interview = parse_date(app.get("interview_date"))
        if interview and app.get("interview_status") == "Scheduled":
            days = (interview - today).days
            if days < 0:
                out.append(Reminder(app_id, "interview_passed", interview, days, None,
                                    f"Interview date has passed; update the interview status: {label}."))
            else:
                level = reminder_level(days)
                if level:
                    out.append(Reminder(app_id, "interview", interview, days, level,
                                        f"Interview {_when(days)}: {label}."))

        follow_up = parse_date(app.get("follow_up_date"))
        has_follow_up = False
        if follow_up and follow_up <= today:
            has_follow_up = True
            days = (follow_up - today).days
            note = str(app.get("follow_up_note") or "").strip()
            extra = f" ({note})" if note else ""
            out.append(Reminder(app_id, "follow_up", follow_up, days, None,
                                f"Follow-up due: {label}{extra}."))

        updated = parse_date(app.get("updated_at"))
        if status in WAITING_STATUSES and updated and not has_follow_up:
            idle = (today - updated).days
            if idle >= STALE_DAYS:
                out.append(Reminder(app_id, "stale", None, None, None,
                                    f"No update for {idle} days; consider a follow-up: {label}."))

    out.sort(key=lambda r: (r.due or today, KIND_ORDER[r.kind], r.application_id or 0))
    return out


def dashboard(apps: list[dict], today: date) -> dict:
    """Counts for the tracker dashboard."""
    rems = reminders(apps, today)
    return {
        "total": len(apps),
        "active": sum(1 for a in apps if is_active(a)),
        "completed": sum(1 for a in apps if not is_active(a)),
        "upcoming_deadlines": sum(1 for r in rems if r.kind == "deadline"),
        "overdue_deadlines": sum(1 for r in rems if r.kind == "overdue_deadline"),
        "interviews_scheduled": sum(
            1 for a in apps
            if is_active(a) and a.get("interview_status") == "Scheduled"
            and (parse_date(a.get("interview_date")) or today) >= today
        ),
        "offers": sum(1 for a in apps if a.get("status") == "Offer received"),
        "rejected": sum(1 for a in apps if a.get("status") == "Rejected"),
        "withdrawn": sum(1 for a in apps if a.get("status") == "Withdrawn"),
    }


def _in_range(value, start: date | None, end: date | None) -> bool:
    if start is None and end is None:
        return True
    d = parse_date(value)
    if d is None:
        return False
    if start and d < start:
        return False
    if end and d > end:
        return False
    return True


def filter_apps(
    apps: list[dict],
    company: str = "",
    role: str = "",
    statuses: list[str] | None = None,
    deadline_from: date | None = None,
    deadline_to: date | None = None,
    applied_from: date | None = None,
    applied_to: date | None = None,
    active: bool | None = None,
) -> list[dict]:
    """Filter by company / role text (case-insensitive, part of the name),
    status list, deadline range, application-date range and active/completed."""
    company = company.strip().lower()
    role = role.strip().lower()
    out = []
    for app in apps:
        if company and company not in str(app.get("company") or "").lower():
            continue
        if role and role not in str(app.get("title") or "").lower():
            continue
        if statuses and app.get("status") not in statuses:
            continue
        if active is not None and is_active(app) != active:
            continue
        if not _in_range(app.get("deadline"), deadline_from, deadline_to):
            continue
        if not _in_range(app.get("applied_date"), applied_from, applied_to):
            continue
        out.append(app)
    return out