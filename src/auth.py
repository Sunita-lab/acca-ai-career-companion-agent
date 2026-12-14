"""Accounts for the app: sign up, log in and password hashing (Python standard library only).

Passwords are never stored: only a salted PBKDF2-SHA256 hash. A user belongs to exactly one student.
Sign-up always creates a NEW student; an email that already belongs to a student (for example the
synthetic demo students) cannot be used, so nobody can claim an existing profile. Demo accounts for
existing students are created by scripts/create_demo_users.py.

Limits: no password reset, no email check, no login after a browser refresh (the login lives in the
Streamlit session), and the failed-login counter lives in memory (it resets when the app restarts).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

from src import db

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 200_000
MIN_PASSWORD_LENGTH = 8
MAX_FAILURES = 5
LOCK_SECONDS = 300
GENERIC_LOGIN_ERROR = "Wrong email or password."
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL UNIQUE REFERENCES students(id),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
_FAILURES: dict[str, list[float]] = {}   # email -> times of recent failed logins


class AuthError(ValueError):
    """A sign-up or login problem that can be shown to the person as it is."""


@contextmanager
def _connect():
    conn = db.get_conn()
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        with conn:
            yield conn
    finally:
        conn.close()


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _check_password(password: str) -> None:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise AuthError(f"The password must have at least {MIN_PASSWORD_LENGTH} characters.")


def _user_dict(row) -> dict:
    return {"user_id": row["id"], "student_id": row["student_id"], "name": row["name"], "email": row["email"]}


def _insert_user(student_id: int, email: str, password: str) -> dict:
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO users (student_id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (student_id, email, hash_password(password), datetime.now().isoformat(timespec="seconds")),
            )
            row = conn.execute(
                "SELECT u.id, u.student_id, u.email, s.name FROM users u JOIN students s ON s.id = u.student_id "
                "WHERE u.student_id = ?", (student_id,)).fetchone()
            return _user_dict(row)
    except sqlite3.IntegrityError as e:
        raise AuthError("This email or student already has an account.") from e


def sign_up(name: str, email: str, password: str, phone: str = "") -> dict:
    """Create a new student with an account and return the user."""
    name, email = (name or "").strip(), normalize_email(email)
    problems = []
    if not name:
        problems.append("Please enter your name.")
    if not EMAIL_PATTERN.match(email):
        problems.append("Please enter a valid email address.")
    if len(password or "") < MIN_PASSWORD_LENGTH:
        problems.append(f"The password must have at least {MIN_PASSWORD_LENGTH} characters.")
    if problems:
        raise AuthError(" ".join(problems))
    if db.find_student_by_email(email) is not None:
        raise AuthError("This email is already registered. Log in, or use another email.")
    student_id = db.create_student(name, email, (phone or "").strip())
    return _insert_user(student_id, email, password)


def login(email: str, password: str, now: float | None = None) -> dict:
    """Return the user, or raise AuthError. The same message is used for an unknown email and a wrong password."""
    now = time.time() if now is None else now
    email = normalize_email(email)
    recent = [t for t in _FAILURES.get(email, []) if now - t < LOCK_SECONDS]
    _FAILURES[email] = recent
    if len(recent) >= MAX_FAILURES:
        raise AuthError(f"Too many failed attempts. Please wait {LOCK_SECONDS // 60} minutes and try again.")
    with _connect() as conn:
        row = conn.execute(
            "SELECT u.id, u.student_id, u.email, u.password_hash, s.name FROM users u "
            "JOIN students s ON s.id = u.student_id WHERE u.email = ?", (email,)).fetchone()
    if row:
        ok = verify_password(password or "", row["password_hash"])
    else:
        hash_password(password or "")   # same work as for a real user, so the timing does not tell them apart
        ok = False
    if not ok:
        _FAILURES[email].append(now)
        raise AuthError(GENERIC_LOGIN_ERROR)
    _FAILURES.pop(email, None)
    return _user_dict(row)


def create_user_for_student(student_id: int, password: str) -> dict:
    """Give an existing student (for example a synthetic demo student) an account that uses the student's email."""
    _check_password(password)
    with _connect() as conn:
        student = conn.execute("SELECT id, name, email FROM students WHERE id = ?", (student_id,)).fetchone()
    if student is None:
        raise AuthError(f"Student {student_id} does not exist.")
    email = normalize_email(student["email"])
    if not EMAIL_PATTERN.match(email):
        raise AuthError(f"Student {student_id} has no valid email, so no account can be created.")
    return _insert_user(student_id, email, password)