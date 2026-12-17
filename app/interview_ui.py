"""Interview Crafter: a focused strategy and practice workspace."""
import streamlit as st

from app.assistant_ui import QUESTION_TYPES
from app.common import job_brief, pick_student_and_job
from app.styles import render_crafty_tip
from src.assistant.agent import LLM_MESSAGES
from src.interview.agent import InterviewPrepError, prepare_interview
from src.llm import LLMError


def render_interview(rows):
    render_crafty_tip(
        "Your practice pack is built around the selected internship and your resume projects. "
        "Start with the revision topics, then work through the question categories at your own pace."
    )
    with st.container(border=True):
        picked = pick_student_and_job(rows, "iv")
        if picked is None:
            return
        student_id, job_id, profile, job = picked
        key = (student_id, job_id)
        run_btn = st.button("🎤 Create my interview practice pack", type="primary", key="iv_run")

    if run_btn:
        with st.spinner("Crafty is preparing role-specific questions and a revision plan..."):
            try:
                run = prepare_interview(profile, job)
                result = {"tool": "interview_prep", "data": {"job": job_brief(job), **run.prep.model_dump()}}
                st.session_state["iv_result"] = (key, result, run.attempts)
            except LLMError as e:
                st.error(LLM_MESSAGES.get(e.category, f"AI request failed: {e}"))
            except InterviewPrepError as e:
                st.error(f"Validation failed after 3 tries: {e.problems}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")

    state = st.session_state.get("iv_result")
    if state and state[0] == key:
        data = state[1]["data"]
        col_plan, col_qs = st.columns([1, 1.5], gap="large")

        with col_plan:
            with st.container(border=True):
                st.subheader("🧭 Your interview strategy")
                st.info(data["strategy"])
                st.markdown("#### 📚 Topics to revise")
                for topic in data["revise_topics"]:
                    tag = topic["reason"].replace("_", " ").title()
                    st.markdown(f"- **{topic['topic']}** *({tag})*  \n  <small>{topic['why']}</small>", unsafe_allow_html=True)

        with col_qs:
            with st.container(border=True):
                st.subheader("💬 Practice questions")
                available = [(qtype, label) for qtype, label in QUESTION_TYPES
                             if any(q["type"] == qtype for q in data["questions"])]
                if available:
                    labels = {label: qtype for qtype, label in available}
                    selected_label = st.selectbox("Choose a question category", list(labels), key="iv_category")
                    selected_type = labels[selected_label]
                    questions = [q for q in data["questions"] if q["type"] == selected_type]
                    for number, question in enumerate(questions, 1):
                        difficulty_icon = {"easy": "🟢", "medium": "🟡", "hard": "🔴"}.get(
                            question["difficulty"].lower(), "⚪"
                        )
                        st.markdown(f"**Q{number}. {question['question']}**  \n{difficulty_icon} *Difficulty: {question['difficulty'].title()}*")
                        st.success(f"💡 **How to approach it:** {question['prep_tip']}")
                        if number < len(questions):
                            st.divider()
                st.caption(f"AI calls used: {state[2]}")
