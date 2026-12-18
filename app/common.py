"""Shared pickers for the agent tabs: choose a student with a parsed profile and a target internship."""
import streamlit as st

from src.db import get_profile
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile


TARGET_KEY = "target_job_id"


def target_job_selectbox(label, options, format_func, key):
    """A selectbox for the target internship whose choice is shared by all pages.

    Streamlit forgets a widget's value when its page is not shown, so the chosen job is
    kept in session_state[TARGET_KEY] (a normal key, not a widget key) and restored before
    the widget is drawn. A callback stores a new choice before the page is rerun.
    """
    target = st.session_state.get(TARGET_KEY)
    if target in options:
        st.session_state[key] = target

    def remember():
        st.session_state[TARGET_KEY] = st.session_state[key]

    choice = st.selectbox(label, options=options, format_func=format_func, key=key, on_change=remember)
    st.session_state[TARGET_KEY] = choice
    return choice


def pick_student_and_job(rows, prefix: str):
    """Returns (student_id, job_id, profile, job) or None when no student has a parsed profile.

    Jobs from this student's matching results (if the matching ran) are listed first.
    """
    names = {r["id"]: r["name"] for r in rows}
    ready = [i for i in names if get_profile(i) is not None]
    if not ready:
        st.info("Save a profile with a parsed resume first.")
        return None

    student_id = st.selectbox("Student", options=ready, format_func=lambda i: f"{i} - {names[i]}",
                              key=f"{prefix}_student")
    jobs = load_jobs()
    matched = {}
    mstate = st.session_state.get("match_results")
    if mstate and mstate[0] == student_id:
        matched = {it["job"]["job_id"]: it["match"].score for it in mstate[1]}
    order = list(matched) + sorted(j for j in jobs if j not in matched)

    def job_label(jid):
        prefix_text = f"[match {matched[jid]}/100] " if jid in matched else ""
        return f"{prefix_text}{jid} | {jobs[jid]['title']} | {jobs[jid]['company']}"

    job_id = target_job_selectbox("Target internship", order, job_label, key=f"{prefix}_job")
    profile = CandidateProfile.model_validate_json(get_profile(student_id)["profile_json"])
    return student_id, job_id, profile, jobs[job_id]


def job_brief(job: dict) -> dict:
    return {k: job.get(k) for k in ("job_id", "title", "company", "location", "domain", "duration", "stipend")}