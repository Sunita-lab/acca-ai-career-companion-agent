"""ACCA Streamlit app: log in, then one tab per step (profile, matching, skill gap, interview, resume,
assistant, application tracker). Everything a person sees belongs to the student of their account."""
import sys
from pathlib import Path

# make `src` importable when running `streamlit run app/main.py` from project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.db import init_db, save_resume, list_students, save_profile, resume_exists
from src.resume_parser.parse_resume import parse_resume
from src.resume_parser.extract_text import extract_text_from_pdf
from src.db import get_profile
from src.profile.schema import CandidateProfile
from src.matching.agent import match_profile
from app.skill_gap_ui import render_skill_gap
from app.skill_gap_extras_ui import render_skill_gap_extras
from app.interview_ui import render_interview
from app.resume_ui import render_resume
from app.assistant_ui import render_assistant
from app.tracker_ui import render_tracker
from app.auth_ui import render_auth_gate, render_account_sidebar
from app.guide import TAB_GUIDES, progress

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"

init_db()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

st.title("ACCA: AI Career Companion Agent")

user = render_auth_gate()
if user is None:
    st.stop()          # nothing below is shown before the login
student_id = user["student_id"]


def my_rows():
    """Only the logged-in student: every tab lists just this student."""
    return [r for r in list_students() if r["id"] == student_id]


rows = my_rows()
st.caption("Work through the tabs from left to right, or go straight to the Career assistant. "
           "The sidebar shows your progress.")

tab_profile, tab_match, tab_gap, tab_interview, tab_resume, tab_chat, tab_tracker = st.tabs([
    "1. Profile", "2. Matching", "3. Skill gap", "4. Interview prep",
    "5. Resume & cover letter", "6. Career assistant", "7. Application tracker",
])

# ---------------- 1. Profile ----------------
with tab_profile:
    st.caption(TAB_GUIDES["profile"])
    st.subheader("Your profile")
    st.markdown(f"**Name:** {user['name']}  \n**Email:** {user['email']}")

    with st.form("profile_form"):
        resume = st.file_uploader("Upload resume (PDF)", type=["pdf"])
        submitted = st.form_submit_button("Save resume")

    if submitted:
        if resume is None:
            st.error("Please upload your resume as a PDF.")
        else:
            text = extract_text_from_pdf(resume)
            if not text:
                st.warning("No text found in this PDF. It may be a scanned image.")
            if resume_exists(student_id, text):
                st.info("This resume is already saved for you, so it was not added again.")
            else:
                saved_path = UPLOAD_DIR / f"{student_id}_{resume.name}"
                saved_path.write_bytes(resume.getvalue())
                resume_id = save_resume(student_id, resume.name, str(saved_path), text)
                st.success("Resume saved.")
                if text:
                    with st.spinner("Parsing resume with Gemini..."):
                        try:
                            profile = parse_resume(text)
                            save_profile(student_id, resume_id, profile.model_dump_json())
                            st.success("Resume parsed into a structured profile.")
                            with st.expander("Parsed profile (JSON)"):
                                st.json(profile.model_dump())
                        except Exception as e:
                            st.error(f"Resume parsing failed: {e}")
            with st.expander("Extracted resume text (preview)"):
                st.text(text[:3000])

    st.divider()
    st.subheader("Saved resumes")
    rows = my_rows()
    if any(r["file_name"] for r in rows):
        header = "| Resume | Uploaded |\n|---|---|\n"
        body = "".join(f"| {r['file_name']} | {r['uploaded_at']} |\n" for r in rows if r["file_name"])
        st.markdown(header + body)
    else:
        st.info("No resume yet.")

# ---------------- 2. Matching ----------------
with tab_match:
    st.caption(TAB_GUIDES["match"])
    st.subheader("Find matching internships")

    # Create a dictionary of student names with their IDs as keys
    student_names = {r["id"]: r["name"] for r in rows}

    if not student_names:
        st.info("Save a profile first.")
    else:
        chosen_id = st.selectbox(
            "Select student",
            options=list(student_names.keys()),
            format_func=lambda i: f"{i} - {student_names[i]}",
        )
        if st.button("Find matching internships"):
            saved = get_profile(chosen_id)
            if saved is None:
                st.warning("No parsed profile found for this student. Please upload and parse a resume first.")
            else:
                profile = CandidateProfile.model_validate_json(saved["profile_json"])
                with st.spinner("Finding matches(This may take a minute)..."):
                    try:
                        st.session_state["match_results"] = (chosen_id, match_profile(profile, k=10))
                    except Exception as e:
                        st.error(f"Matching failed: {e}")

        # results are kept in session state so they persist across reruns
        state = st.session_state.get("match_results")
        if state and state[0] == chosen_id:
            for rank, item in enumerate(state[1], 1):
                job, m = item["job"], item["match"]
                title = f"{rank}. {m.score}/100 | {job['title']} | {job['company']} | {job['location']}"
                with st.expander(title):
                    st.markdown(f"**Matched skills:** {', '.join(m.matched_skills) or '-'}")
                    st.markdown(f"**Missing skills:** {', '.join(m.missing_skills) or '-'}")
                    st.markdown(f"**Why:** {m.reasoning}")
                    st.caption(
                        f"{job['job_id']} | {job.get('duration', '')} | "
                        f"{job.get('stipend', '')} | retrieval score {item['job']['retrieval_score']}"
                    )

# ---------------- 3. Skill gap ----------------
with tab_gap:
    st.caption(TAB_GUIDES["gap"])
    render_skill_gap(rows)
    render_skill_gap_extras()

# ---------------- 4. Interview prep ----------------
with tab_interview:
    st.caption(TAB_GUIDES["interview"])
    render_interview(rows)

# ---------------- 5. Resume and cover letter ----------------
with tab_resume:
    st.caption(TAB_GUIDES["resume"])
    render_resume(rows)

# ---------------- 6. Career assistant ----------------
with tab_chat:
    st.caption(TAB_GUIDES["chat"])
    render_assistant(rows)

# ---------------- 7. Application tracker ----------------
with tab_tracker:
    st.caption(TAB_GUIDES["tracker"])
    render_tracker(rows)

# ---------------- Sidebar: account and progress ----------------
# built last, so that it shows the state after this run (for example a resume that was just saved)
_state = st.session_state.get("match_results")
_items, _next_step = progress(student_id, has_matches=bool(_state and _state[0] == student_id))
render_account_sidebar(user, _items, _next_step)