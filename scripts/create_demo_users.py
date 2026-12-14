"""Create accounts for existing (synthetic) students, so that they can log in to the app.

Run: python -m scripts.create_demo_users --password "a-demo-password"
     python -m scripts.create_demo_users --password "a-demo-password" --ids 3 7

By default every student that has a parsed profile and no account yet gets one. The login is the
student's email. All of them get the same password that you give here, so use it only for synthetic
demo students and do not commit it anywhere.
"""
import argparse

from src import auth, db
from src.auth import AuthError


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", required=True)
    parser.add_argument("--ids", type=int, nargs="*", help="only these student ids")
    args = parser.parse_args()
    db.init_db()
    with db.get_conn() as conn:
        auth_ids = {r["student_id"] for r in conn.execute(
            "SELECT student_id FROM users").fetchall()} if _users_table_exists(conn) else set()
        students = conn.execute("SELECT id, name, email FROM students ORDER BY id").fetchall()
    for s in students:
        if args.ids and s["id"] not in args.ids:
            continue
        if s["id"] in auth_ids:
            print(f"{s['id']:>3} {s['name']}: already has an account")
            continue
        if not args.ids and db.get_profile(s["id"]) is None:
            print(f"{s['id']:>3} {s['name']}: skipped (no parsed profile)")
            continue
        try:
            user = auth.create_user_for_student(s["id"], args.password)
            print(f"{s['id']:>3} {s['name']}: account created, login = {user['email']}")
        except AuthError as e:
            print(f"{s['id']:>3} {s['name']}: not created ({e})")


def _users_table_exists(conn) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone() is not None


if __name__ == "__main__":
    main()