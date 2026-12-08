"""Interview preparation tab: questions of five types and a revision plan for one internship."""
import streamlit as st

from app.assistant_ui import render_result
from app.common import job_brief, pick_student_and_job
from src.assistant.agent import LLM_MESSAGES
from src.interview.agent import InterviewPrepError, prepare_interview
from src.llm import LLMError


def render_interview(rows):
    st.subheader("Interview preparation")
    picked = pick_student_and_job(rows, "iv")
    if picked is None:
        return
    student_id, job_id, profile, job = picked
    key = (student_id, job_id)

    if st.button("Generate interview preparation", key="iv_run"):
        with st.spinner("Preparing questions and a revision plan (this may take a minute)..."):
            try:
                run = prepare_interview(profile, job)
                result = {"tool": "interview_prep", "data": {"job": job_brief(job), **run.prep.model_dump()}}
                st.session_state["iv_result"] = (key, result, run.attempts)
            except LLMError as e:
                st.error(LLM_MESSAGES.get(e.category, f"AI request failed: {e}"))
            except InterviewPrepError as e:
                st.error(f"The AI answer failed validation after 3 tries: {e.problems}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")

    state = st.session_state.get("iv_result")
    if state and state[0] == key:
        render_result(state[1])
        st.caption("Questions are tied to this job's skills and responsibilities and to your own profile; "
                   f"they come from an AI model and can still be imperfect. AI calls used: {state[2]}")