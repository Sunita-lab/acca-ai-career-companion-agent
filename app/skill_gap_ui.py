"""Skill Gap section of the Streamlit app."""
import streamlit as st

from src.db import get_profile
from src.llm import LLMError
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.agent import GapAnalysisError, analyze_gap
from src.skill_gap.baseline import baseline_gap

LLM_MESSAGES = {
    "rate_limit": "The AI service is rate-limited right now. Wait about a minute and try again.",
    "daily_quota": "The daily AI quota looks exhausted. Try again later.",
    "unavailable": "The AI service is busy. Try again in a minute.",
    "timeout": "The AI service did not answer in time. Try again.",
    "fatal": "The AI request was rejected. Check the API key and model names in .env.",
}


def _pct(x):
    return "-" if x is None else f"{round(x * 100)}%"


def render_skill_gap(rows):
    st.subheader("Skill gap analysis")
    names = {r["id"]: r["name"] for r in rows}
    ready = [i for i in names if get_profile(i) is not None]
    if not ready:
        st.info("Save a profile with a parsed resume first.")
        return

    student_id = st.selectbox(
        "Student", options=ready, format_func=lambda i: f"{i} - {names[i]}", key="sg_student"
    )

    # jobs from this student's matching results come first (if the matching ran)
    jobs = load_jobs()
    matched = {}
    mstate = st.session_state.get("match_results")
    if mstate and mstate[0] == student_id:
        matched = {it["job"]["job_id"]: it["match"].score for it in mstate[1]}
    order = list(matched) + sorted(j for j in jobs if j not in matched)

    def job_label(jid):
        prefix = f"[match {matched[jid]}/100] " if jid in matched else ""
        return f"{prefix}{jid} | {jobs[jid]['title']} | {jobs[jid]['company']}"

    job_id = st.selectbox("Target internship", options=order, format_func=job_label, key="sg_job")

    profile = CandidateProfile.model_validate_json(get_profile(student_id)["profile_json"])
    job = jobs[job_id]

    # rule-based check: instant, no AI call
    base = baseline_gap(profile, job)
    st.markdown("**Quick check (rule-based, no AI)**")
    st.markdown(
        f"- Required skills covered: {_pct(base.required_coverage)}\n"
        f"- Preferred skills covered: {_pct(base.preferred_coverage)}\n"
        f"- Missing required: {', '.join(base.missing_required) or '-'}\n"
        f"- Missing preferred: {', '.join(base.missing_preferred) or '-'}"
    )

    key = (student_id, job_id)
    if st.button("Get AI learning plan", key="sg_run"):
        with st.spinner("Writing your learning plan (this may take a minute)..."):
            try:
                st.session_state["sg_result"] = (key, analyze_gap(profile, job))
            except LLMError as e:
                st.error(LLM_MESSAGES.get(e.category, f"AI request failed: {e}"))
            except GapAnalysisError as e:
                st.error(f"The AI answer failed validation after 3 tries: {e.problems}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")

    # results stay in session state so they survive reruns
    state = st.session_state.get("sg_result")
    if state and state[0] == key:
        run = state[1]
        st.markdown(f"**Summary:** {run.analysis.summary}")
        if not run.analysis.gaps:
            st.success("No skill gaps for this job, so the AI was not called.")
        for g in sorted(run.analysis.gaps, key=lambda x: x.priority):
            with st.expander(f"{g.priority}. {g.skill} ({g.importance})"):
                st.markdown(f"**Why it matters:** {g.why_it_matters}")
                st.markdown("**How to learn it:**")
                st.markdown("\n".join(f"{n}. {s}" for n, s in enumerate(g.learning_steps, 1)))
                st.markdown(f"**Project idea:** {g.project_idea}")
        st.caption(f"AI calls used: {run.attempts}")