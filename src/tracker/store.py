"""SQLite storage for the application tracker.

Uses the same database as the rest of the app (src/db.py, data/acca.db).
The three tracker tables are created on first use, so src/db.py and the
app's startup code do not change:
  applications           one row per internship a student tracks
  application_events     history: created, status changes, other updates, notes
  application_documents  tailored resumes and cover letters (every version)

Field rules (required fields, statuses, date format) live in logic.py.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime

from src import db
from src.tracker.logic import NOT_APPLIED_STATUSES, validate_application

DOCUMENT_KINDS = ("resume", "cover_letter")

EDITABLE_FIELDS = (
    "company", "title", "description", "location", "status",
    "applied_date", "deadline", "interview_date", "interview_status",
    "follow_up_date", "follow_up_note",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id),
    job_id TEXT,
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    location TEXT,
    status TEXT NOT NULL,
    applied_date TEXT,
    deadline TEXT,
    interview_date TEXT,
    interview_status TEXT NOT NULL DEFAULT 'Not scheduled',
    follow_up_date TEXT,
    follow_up_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (student_id, job_id)
);
CREATE TABLE IF NOT EXISTS application_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    old_status TEXT,
    new_status TEXT,
    text TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS application_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class TrackerError(ValueError):
    """Invalid tracker input; `problems` lists every problem found."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _clean(value):
    """Store empty strings as NULL and dates as 'YYYY-MM-DD' text."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


@contextmanager
def _connect():
    conn = db.get_conn()
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        with conn:  # one transaction: commit on success, roll back on error
            yield conn
    finally:
        conn.close()


def _log(conn, app_id, kind, text=None, old_status=None, new_status=None):
    conn.execute(
        "INSERT INTO application_events "
        "(application_id, kind, old_status, new_status, text, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (app_id, kind, old_status, new_status, text, _now()),
    )


def _touch(conn, app_id):
    conn.execute("UPDATE applications SET updated_at = ? WHERE id = ?", (_now(), app_id))


def find_application(student_id: int, job_id: str):
    """Id of this student's application for job_id, or None."""
    if not job_id:
        return None
    with _connect() as conn:
        row = conn.execute(
            "SELECT id FROM applications WHERE student_id = ? AND job_id = ?",
            (student_id, job_id),
        ).fetchone()
        return row["id"] if row else None


def add_application(student_id: int, company: str, title: str, status: str = "Saved",
                    job_id: str | None = None, note: str = "", **fields) -> int:
    """Add one internship to a student's tracker; returns the application id.

    `fields` may hold any of EDITABLE_FIELDS. Raises TrackerError for invalid
    fields or when the student already tracks this job_id.
    """
    unknown = set(fields) - set(EDITABLE_FIELDS)
    if unknown:
        raise TrackerError([f"Unknown field(s): {', '.join(sorted(unknown))}."])
    record = {k: _clean(fields.get(k)) for k in EDITABLE_FIELDS}
    record.update(company=_clean(company), title=_clean(title), status=status)
    record["interview_status"] = record["interview_status"] or "Not scheduled"
    problems = validate_application(record)
    if problems:
        raise TrackerError(problems)
    job_id = _clean(job_id)
    existing = find_application(student_id, job_id)
    if existing:
        raise TrackerError([f"This internship is already in the tracker (application {existing})."])

    now = _now()
    cols = ["student_id", "job_id", *EDITABLE_FIELDS, "created_at", "updated_at"]
    values = [student_id, job_id, *(record[k] for k in EDITABLE_FIELDS), now, now]
    with _connect() as conn:
        cur = conn.execute(
            f"INSERT INTO applications ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            values,
        )
        app_id = cur.lastrowid
        _log(conn, app_id, "created", new_status=status)
        if _clean(note):
            _log(conn, app_id, "note", text=_clean(note))
        return app_id


def add_from_job(student_id: int, job, status: str = "Saved", note: str = "", **fields) -> int:
    """Add a posting from the dataset; company, title, description, location
    and job_id are copied from it. `job` may be a dict (as returned by
    load_jobs()) or a JobPosting."""
    if isinstance(job, dict):
        get = job.get
    else:
        def get(key):
            return getattr(job, key, None)
    return add_application(
        student_id, company=get("company"), title=get("title"), status=status,
        job_id=get("job_id"), note=note,
        description=get("description"), location=get("location"), **fields,
    )


def get_application(app_id: int):
    with _connect() as conn:
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
        return dict(row) if row else None


def list_applications(student_id: int) -> list[dict]:
    """All applications of one student, most recently updated first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM applications WHERE student_id = ? ORDER BY updated_at DESC, id DESC",
            (student_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def update_application(app_id: int, today: date | None = None, **changes) -> dict:
    """Change any of EDITABLE_FIELDS; returns the updated application.

    Status changes and other changes are written to the history. When the
    status moves past 'Planning to apply' and no application date is set,
    the application date is set to today.
    """
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise TrackerError([f"Unknown field(s): {', '.join(sorted(unknown))}."])
    current = get_application(app_id)
    if current is None:
        raise TrackerError([f"Application {app_id} not found."])

    new = dict(current)
    new.update({k: _clean(v) for k, v in changes.items()})
    new["interview_status"] = new["interview_status"] or "Not scheduled"
    old_status, new_status = current["status"], new["status"]
    if (new_status != old_status and old_status in NOT_APPLIED_STATUSES
            and new_status not in NOT_APPLIED_STATUSES and not new["applied_date"]):
        new["applied_date"] = (today or date.today()).isoformat()

    problems = validate_application(new)
    if problems:
        raise TrackerError(problems)
    changed = [k for k in EDITABLE_FIELDS if new[k] != current[k]]
    if not changed:
        return current

    with _connect() as conn:
        conn.execute(
            f"UPDATE applications SET {', '.join(f'{k} = ?' for k in changed)}, updated_at = ? "
            "WHERE id = ?",
            [*(new[k] for k in changed), _now(), app_id],
        )
        if "status" in changed:
            _log(conn, app_id, "status_change", old_status=old_status, new_status=new_status)
        others = [k for k in changed if k != "status"]
        if others:
            _log(conn, app_id, "update", text="Changed: " + ", ".join(others))
    return get_application(app_id)


def add_note(app_id: int, text: str) -> int:
    text = _clean(text)
    if not text:
        raise TrackerError(["A note cannot be empty."])
    if get_application(app_id) is None:
        raise TrackerError([f"Application {app_id} not found."])
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO application_events (application_id, kind, text, created_at) "
            "VALUES (?, 'note', ?, ?)",
            (app_id, text, _now()),
        )
        _touch(conn, app_id)
        return cur.lastrowid


def list_events(app_id: int) -> list[dict]:
    """History of one application, oldest first."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM application_events WHERE application_id = ? ORDER BY id",
            (app_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def save_document(app_id: int, kind: str, content: str) -> int:
    """Save a generated resume or cover letter with an application.
    Every save is a new version; nothing is overwritten."""
    if kind not in DOCUMENT_KINDS:
        raise TrackerError([f"Document kind must be one of {DOCUMENT_KINDS}."])
    if not _clean(content):
        raise TrackerError(["Document text is empty."])
    if get_application(app_id) is None:
        raise TrackerError([f"Application {app_id} not found."])
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO application_documents (application_id, kind, content, created_at) "
            "VALUES (?, ?, ?, ?)",
            (app_id, kind, content, _now()),
        )
        _log(conn, app_id, "update", text=f"Saved {kind.replace('_', ' ')}")
        _touch(conn, app_id)
        return cur.lastrowid


def list_documents(app_id: int, kind: str | None = None) -> list[dict]:
    """Saved documents of one application, newest first."""
    sql = "SELECT * FROM application_documents WHERE application_id = ?"
    args: list = [app_id]
    if kind:
        sql += " AND kind = ?"
        args.append(kind)
    with _connect() as conn:
        rows = conn.execute(sql + " ORDER BY id DESC", args).fetchall()
        return [dict(r) for r in rows]


def latest_document(app_id: int, kind: str):
    docs = list_documents(app_id, kind)
    return docs[0] if docs else None


def delete_application(app_id: int) -> bool:
    """Delete an application with its history and documents."""
    with _connect() as conn:
        cur = conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
        return cur.rowcount > 0


def save_application_documents(student_id: int, job, resume_text: str, cover_letter: str,
                               status: str = "Planning to apply") -> tuple[int, bool]:
    """Save a generated resume and cover letter with the student's application
    for `job` (a dict from load_jobs() or a JobPosting).

    The application is created first when the student does not track this
    job yet; an existing application keeps its status. Both texts are checked
    before anything is written. Returns (application_id, application_created).
    """
    problems = []
    if not _clean(resume_text):
        problems.append("The resume text is empty.")
    if not _clean(cover_letter):
        problems.append("The cover letter text is empty.")
    if problems:
        raise TrackerError(problems)
    job_id = job.get("job_id") if isinstance(job, dict) else getattr(job, "job_id", None)
    app_id = find_application(student_id, job_id)
    created = app_id is None
    if created:
        app_id = add_from_job(student_id, job, status=status)
    save_document(app_id, "resume", resume_text)
    save_document(app_id, "cover_letter", cover_letter)
    return app_id, created