"""Resume and cover letter tab: tailored materials for one internship, editable by the student."""
import streamlit as st

from app.common import pick_student_and_job
from src.assistant.agent import LLM_MESSAGES
from src.llm import LLMError
from src.resume.agent import ApplicationError, tailor_application


def render_resume(rows):
    st.subheader("Resume and cover letter")
    picked = pick_student_and_job(rows, "rs")
    if picked is None:
        return
    student_id, job_id, profile, job = picked
    key = (student_id, job_id)

    if st.button("Tailor resume and cover letter", key="rs_run"):
        with st.spinner("Writing tailored materials (this may take a minute)..."):
            try:
                run = tailor_application(profile, job)
                st.session_state["rs_result"] = (key, run.resume_text, run.app.cover_letter, run.attempts)
            except LLMError as e:
                st.error(LLM_MESSAGES.get(e.category, f"AI request failed: {e}"))
            except ApplicationError as e:
                st.error(f"The AI answer failed validation after 3 tries: {e.problems}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")

    state = st.session_state.get("rs_result")
    if state and state[0] == key:
        tag = f"{student_id}_{job_id}"
        st.markdown("**Resume** (you can edit the text below)")
        st.text_area("Resume text", value=state[1], height=380, key=f"rs_resume_{tag}", label_visibility="collapsed")
        st.markdown("**Cover letter** (you can edit the text below)")
        st.text_area("Cover letter text", value=state[2], height=320, key=f"rs_letter_{tag}", label_visibility="collapsed")
        st.caption("Education, experience and certifications are copied from your profile; skills, projects "
                   "and numbers are checked against it. The wording comes from an AI model, so please read "
                   f"it carefully before sending. AI calls used: {state[3]}")