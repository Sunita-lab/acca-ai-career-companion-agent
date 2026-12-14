"""Offline tests for src/auth.py (temporary database, no API calls).

Run: python -m scripts.test_auth
The real data/acca.db is never opened.
"""
import gc
import tempfile
from pathlib import Path

from src import db

REAL_DB = db.DB_PATH
tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
db.DB_PATH = Path(tmp_dir.name) / "test_auth.db"
assert db.DB_PATH != REAL_DB

from src import auth  # noqa: E402
from src.auth import AuthError  # noqa: E402

results = []


def check(name, ok):
    results.append(bool(ok))
    print(f"{'OK  ' if ok else 'FAIL'} {name}")


def error_of(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except AuthError as e:
        return str(e)
    return None


db.init_db()

print("--- password hashing")
h1, h2 = auth.hash_password("correct horse"), auth.hash_password("correct horse")
check("hash has the documented format", h1.startswith("pbkdf2_sha256$200000$") and h1.count("$") == 3)
check("the same password gives different hashes (random salt)", h1 != h2)
check("the right password verifies", auth.verify_password("correct horse", h1))
check("a wrong password does not verify", not auth.verify_password("correct hors", h1))
check("a broken stored value is rejected, not an error", not auth.verify_password("x", "garbage") and not auth.verify_password("x", "a$b$c$d"))

print("\n--- sign up")
u = auth.sign_up("  Asha Test ", "  Asha@Example.com ", "longenough1", phone=" 9999 ")
check("sign up returns the user and creates a student",
      u["name"] == "Asha Test" and u["email"] == "asha@example.com" and u["student_id"] >= 1)
with db.get_conn() as c:
    st_row = c.execute("SELECT * FROM students WHERE id = ?", (u["student_id"],)).fetchone()
    user_rows = c.execute("SELECT * FROM users").fetchall()
check("the student row has the cleaned name, email and phone",
      (st_row["name"], st_row["email"], st_row["phone"]) == ("Asha Test", "asha@example.com", "9999"))
check("the password is not stored in any column",
      all("longenough1" not in str(v) for r in user_rows for v in tuple(r)))
check("same email again (other letter case) is refused",
      "already registered" in (error_of(auth.sign_up, "Other", "ASHA@example.com", "longenough1") or ""))
check("short password is refused", "at least 8" in (error_of(auth.sign_up, "B", "b@example.com", "short") or ""))
check("invalid email is refused", "valid email" in (error_of(auth.sign_up, "B", "not-an-email", "longenough1") or ""))
check("empty name is refused", "name" in (error_of(auth.sign_up, "  ", "c@example.com", "longenough1") or ""))
check("several problems are reported together",
      (error_of(auth.sign_up, "", "bad", "x") or "").count(".") >= 3)
legacy = db.create_student("Legacy Student", "legacy@example.com", "")
check("an email that belongs to an existing student cannot be claimed by sign up",
      "already registered" in (error_of(auth.sign_up, "Thief", "legacy@example.com", "longenough1") or ""))

print("\n--- login")
auth._FAILURES.clear()
check("login works (email is trimmed and not case sensitive)",
      auth.login(" ASHA@example.com ", "longenough1")["student_id"] == u["student_id"])
m1 = error_of(auth.login, "asha@example.com", "wrong password")
m2 = error_of(auth.login, "nobody@example.com", "whatever123")
check("wrong password and unknown email give the same message", m1 == m2 == auth.GENERIC_LOGIN_ERROR)
check("empty fields are a normal login error", error_of(auth.login, "", "") == auth.GENERIC_LOGIN_ERROR)

print("\n--- failed-login limit")
auth._FAILURES.clear()
t0 = 1_000_000.0
for i in range(auth.MAX_FAILURES):
    error_of(auth.login, "asha@example.com", "bad", now=t0 + i)
locked = error_of(auth.login, "asha@example.com", "longenough1", now=t0 + 10)
check("after 5 failures even the right password is refused", locked and "Too many failed attempts" in locked)
check("the lock ends after the waiting time",
      auth.login("asha@example.com", "longenough1", now=t0 + auth.LOCK_SECONDS + 10)["email"] == "asha@example.com")
auth._FAILURES.clear()
for i in range(3):
    error_of(auth.login, "asha@example.com", "bad", now=t0 + i)
auth.login("asha@example.com", "longenough1", now=t0 + 5)
check("a successful login resets the counter", "asha@example.com" not in auth._FAILURES)
auth._FAILURES.clear()
for i in range(auth.MAX_FAILURES):
    error_of(auth.login, "asha@example.com", "bad", now=t0 + i)
check("another email is not locked by these failures",
      error_of(auth.login, "other@example.com", "bad", now=t0 + 6) == auth.GENERIC_LOGIN_ERROR)

print("\n--- accounts for existing students")
d = auth.create_user_for_student(legacy, "demo-password-1")
check("an existing student gets an account with the student's email", d["email"] == "legacy@example.com" and d["student_id"] == legacy)
check("and can log in", auth.login("legacy@example.com", "demo-password-1")["student_id"] == legacy)
check("a second account for the same student is refused", bool(error_of(auth.create_user_for_student, legacy, "demo-password-1")))
check("unknown student is refused", "does not exist" in (error_of(auth.create_user_for_student, 9999, "demo-password-1") or ""))
no_email = db.create_student("No Email", "", "")
check("student without an email is refused", "no valid email" in (error_of(auth.create_user_for_student, no_email, "demo-password-1") or ""))
check("short demo password is refused", "at least 8" in (error_of(auth.create_user_for_student, no_email, "short") or ""))
check("real database path was never used", db.DB_PATH != REAL_DB)

print(f"\n{sum(results)}/{len(results)} checks OK")
gc.collect()
tmp_dir.cleanup()