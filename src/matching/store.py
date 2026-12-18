"""Saved matching results, so a student's opportunity list survives a new login.

One row per matching run (student, time, a fingerprint of the profile that was scored, the results).
The latest run is shown again; older runs stay in the table (useful for checking how much scores vary).
The table is created on first use, so src/db.py does not change.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from datetime import datetime, timezone

from src import db
from src.matching.score import MatchResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS match_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id),
    created_at TEXT NOT NULL,
    profile_fingerprint TEXT NOT NULL,
    results_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_match_runs_student ON match_runs(student_id, id);
"""


@contextmanager
def _conn():
    conn = db.get_conn()
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _json_default(obj):
    return float(obj) if hasattr(obj, "__float__") else str(obj)


def fingerprint(profile_json: str) -> str:
    """Short hash of the saved profile, used to notice that the profile changed after scoring."""
    return hashlib.sha1(profile_json.encode("utf-8")).hexdigest()[:12]


def save_run(student_id: int, profile_json: str, results: list[dict]) -> str:
    """Store one matching run (the list returned by match_profile) and return its UTC time."""
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = [{"job": item["job"], "match": item["match"].model_dump()} for item in results]
    with _conn() as conn:
        conn.execute(
            "INSERT INTO match_runs (student_id, created_at, profile_fingerprint, results_json) "
            "VALUES (?, ?, ?, ?)",
            (student_id, created, fingerprint(profile_json), json.dumps(payload, default=_json_default)),
        )
    return created


def load_latest(student_id: int) -> dict | None:
    """Latest saved run: {"created_at", "fingerprint", "results"} (results shaped like match_profile's)."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT created_at, profile_fingerprint, results_json FROM match_runs "
            "WHERE student_id = ? ORDER BY id DESC LIMIT 1", (student_id,),
        ).fetchone()
    if row is None:
        return None
    try:
        results = [{"job": it["job"], "match": MatchResult.model_validate(it["match"])}
                   for it in json.loads(row["results_json"])]
    except (ValueError, KeyError, TypeError):
        return None
    return {"created_at": row["created_at"], "fingerprint": row["profile_fingerprint"], "results": results}


def count_runs(student_id: int) -> int:
    with _conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM match_runs WHERE student_id = ?", (student_id,)).fetchone()[0]