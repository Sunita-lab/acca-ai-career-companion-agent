"""Extra skill-gap checks in the Streamlit app: partially demonstrated skills,
experience, and education/qualification requirements."""
import streamlit as st

from app.skill_gap_ui import LLM_MESSAGES
from src.db import get_profile
from src.llm import LLMError
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile
from src.skill_gap.extras import experience_check, partially_demonstrated
from src.skill_gap.qualification_agent import QualificationError, check_qualifications

VERDICT_LABELS = {
    "met": "Met",
    "partly_shown": "Partly shown",
    "not_shown": "Not shown in profile",
}


def _experience_text(chk) -> str:
    asked = chk.required_text or "not stated"
    if chk.status == "no_requirement":
        return f"The posting asks for: {asked}. No experience gap."
    if chk.status == "gap":
        return f"The posting asks for: {asked}, but your profile lists no experience."
    if chk.status == "needs_review":
        return (f"The posting asks for: {asked}. Your profile lists {chk.student_entries} "
                "experience entries; durations are not compared automatically, so please check yourself.")
    return f"The posting's experience requirement ({asked}) could not be read automatically."


def render_skill_gap_extras():
    student_id = st.session_state.get("sg_student")
    job_id = st.session_state.get("sg_job")
    if student_id is None or job_id is None:
        return
    saved = get_profile(student_id)
    jobs = load_jobs()
    if saved is None or job_id not in jobs:
        return
    profile = CandidateProfile.model_validate_json(saved["profile_json"])
    job = jobs[job_id]

    st.markdown("**More checks for this internship**")

    # instant checks, computed in code (no AI)
    partial = partially_demonstrated(profile, job)
    if partial:
        st.markdown(
            "- **Partly demonstrated (listed in your skills, but not shown in any project):** "
            + ", ".join(partial)
        )
    else:
        st.markdown("- **Partly demonstrated:** none found")
    st.markdown("- **Experience:** " + _experience_text(experience_check(profile, job)))

    # education and qualifications: AI check on request
    key = (student_id, job_id)
    if st.button("Check education and qualifications (AI)", key="sq_run"):
        with st.spinner("Checking education and qualifications (this may take a minute)..."):
            try:
                st.session_state["sq_result"] = (key, check_qualifications(profile, job))
            except LLMError as e:
                st.error(LLM_MESSAGES.get(e.category, f"AI request failed: {e}"))
            except QualificationError as e:
                st.error(f"The AI answer failed validation after 3 tries: {e.problems}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")

    state = st.session_state.get("sq_result")
    if state and state[0] == key:
        run = state[1]
        for c in run.result.checks:
            with st.expander(f"{VERDICT_LABELS[c.verdict]}: {c.requirement}"):
                st.markdown(f"**Type:** {c.kind}")
                st.markdown(f"**Evidence from your profile:** {c.evidence or '-'}")
                st.markdown(f"**Note:** {c.note}")
        st.caption(
            "Verdicts come from an AI model and can be wrong. 'Not shown' means your profile "
            f"does not show it, not that you lack it. AI calls used: {run.attempts}"
        )