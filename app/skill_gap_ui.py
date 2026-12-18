"""Skill Gap section of the Streamlit app — Split Studio Layout."""
import streamlit as st

from app.common import target_job_selectbox
from app.styles import render_crafty_tip, render_pills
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


def render_skill_gap(rows):
    render_crafty_tip(
        "Pick any internship below to see your instant skill coverage on the left, "
        "and generate a step-by-step project & learning roadmap on the right!"
    )
    names = {r["id"]: r["name"] for r in rows}
    ready = [i for i in names if get_profile(i) is not None]
    if not ready:
        st.info("Start with Profile Crafter and upload a synthetic resume first.")
        return

    with st.container(border=True):
        c1, c2 = st.columns([1, 2.2])
        with c1:
            student_id = st.selectbox(
                "Student profile", options=ready, format_func=lambda i: f"{names[i]} (ID: {i})", key="sg_student"
            )
        jobs = load_jobs()
        matched = {}
        mstate = st.session_state.get("match_results")
        if mstate and mstate[0] == student_id:
            matched = {it["job"]["job_id"]: it["match"].score for it in mstate[1]}
        order = list(matched) + sorted(j for j in jobs if j not in matched)

        def job_label(jid):
            prefix = f"★ {matched[jid]}% Match · " if jid in matched else ""
            return f"{prefix}{jid} — {jobs[jid]['title']} ({jobs[jid]['company']})"

        with c2:
            job_id = target_job_selectbox("Target internship", order, job_label, key="sg_job")

    profile = CandidateProfile.model_validate_json(get_profile(student_id)["profile_json"])
    job = jobs[job_id]
    base = baseline_gap(profile, job)

    col_left, col_right = st.columns([1, 1.35], gap="large")

    # Left Panel: Instant Rule-Based Radar
    with col_left:
        with st.container(border=True):
            st.subheader("📊 Your skill snapshot")
            req_pct = round((base.required_coverage or 0) * 100)
            pref_pct = round((base.preferred_coverage or 0) * 100)

            st.markdown(f"**Required Skills Coverage:** `{req_pct}%`")
            st.progress(req_pct / 100)
            st.markdown(f"**Preferred Skills Coverage:** `{pref_pct}%`")
            st.progress(pref_pct / 100)

            st.divider()
            st.markdown("🚨 **Missing Required Skills**")
            render_pills(base.missing_required, variant="red", empty_text="None — all required skills covered! 🎉")

            st.markdown("🟡 **Missing Preferred Skills**")
            render_pills(base.missing_preferred, variant="amber", empty_text="None — all preferred skills covered!")

    # Right Panel: Crafty's learning roadmap
    with col_right:
        with st.container(border=True):
            h1, h2 = st.columns([1.6, 1], vertical_alignment="center")
            h1.subheader("🧭 Crafty's learning roadmap")
            run_clicked = h2.button("✨ Generate Roadmap", type="primary", key="sg_run", use_container_width=True)

            key = (student_id, job_id)
            if run_clicked:
                with st.spinner("Crafty is building your personalized learning plan..."):
                    try:
                        st.session_state["sg_result"] = (key, analyze_gap(profile, job))
                    except LLMError as e:
                        st.error(LLM_MESSAGES.get(e.category, f"AI request failed: {e}"))
                    except GapAnalysisError as e:
                        st.error(f"Validation failed after 3 tries: {e.problems}")
                    except Exception as e:  # noqa: BLE001
                        st.error(f"Unexpected error: {e}")

            state = st.session_state.get("sg_result")
            if state and state[0] == key:
                run = state[1]
                st.info(run.analysis.summary)
                if not run.analysis.gaps:
                    st.success("Zero skill gaps found — you're ready to apply right away!")
                for g in sorted(run.analysis.gaps, key=lambda x: x.priority):
                    with st.expander(f"Priority #{g.priority}: {g.skill} ({g.importance})", expanded=(g.priority == 1)):
                        st.markdown(f"**Why it matters:** {g.why_it_matters}")
                        st.markdown("**Actionable Steps:**")
                        st.markdown("\n".join(f"{n}. {s}" for n, s in enumerate(g.learning_steps, 1)))
                        st.success(f"💡 **Mini-Project Idea:** {g.project_idea}")
                st.caption(f"AI calls used: {run.attempts}")
            else:
                st.caption("Click **Generate Roadmap** to get prioritized learning steps and mini-project ideas for every missing skill.")