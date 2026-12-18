"""Read-only helpers for the Profile Crafter page: the latest saved resume and profile of a student."""
from __future__ import annotations

from contextlib import closing

from src import db


def latest_resume(student_id: int) -> dict | None:
    with closing(db.get_conn()) as conn:
        row = conn.execute(
            "SELECT id, file_name, uploaded_at, raw_text FROM resumes "
            "WHERE student_id = ? ORDER BY id DESC LIMIT 1", (student_id,),
        ).fetchone()
    return dict(row) if row else None


def latest_profile(student_id: int) -> dict | None:
    """Latest saved profile: id, resume_id, profile_json, created_at (and the resume's file name)."""
    with closing(db.get_conn()) as conn:
        row = conn.execute(
            "SELECT p.id, p.resume_id, p.profile_json, p.created_at, r.file_name "
            "FROM candidate_profiles p LEFT JOIN resumes r ON r.id = p.resume_id "
            "WHERE p.student_id = ? ORDER BY p.id DESC LIMIT 1", (student_id,),
        ).fetchone()
    return dict(row) if row else None