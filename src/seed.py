"""Create the synthetic demo accounts at app start (used on hosting with non-durable storage).

Runs only when DEMO_PASSWORD is set. Accounts that already exist are left unchanged.
Emails are demo1@example.com, demo2@example.com, ... (one per profile in data/eval/profiles.json).
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from src import auth, db
from src.profile.schema import CandidateProfile

PROFILES_PATH = Path(__file__).resolve().parent.parent / "data" / "eval" / "profiles.json"
_LOCK = threading.Lock()


def _load_profiles() -> list[CandidateProfile]:
    data = json.loads(PROFILES_PATH.read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else list(data.values())
    return [CandidateProfile.model_validate(item.get("profile", item)) for item in items]


def seed_demo_users() -> int:
    """Create any missing demo account and return how many were created."""
    password = os.getenv("DEMO_PASSWORD", "")
    if len(password) < auth.MIN_PASSWORD_LENGTH:
        return 0
    created = 0
    with _LOCK:
        for number, profile in enumerate(_load_profiles(), 1):
            email = f"demo{number}@example.com"
            if db.find_student_by_email(email) is not None:
                continue
            user = auth.sign_up(profile.name or f"Demo Student {number}", email, password)
            resume_id = db.save_resume(user["student_id"], f"demo_resume_{number}.pdf", "",
                                       "Synthetic demo resume (placeholder text).")
            db.save_profile(user["student_id"], resume_id, profile.model_dump_json())
            created += 1
    return created