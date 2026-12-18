"""Profile Crafter page: shows the saved profile and lets the student replace the resume."""
import html

import streamlit as st

from app.styles import render_pills
from src.db import resume_exists, save_profile, save_resume
from src.profile.info import latest_profile, latest_resume
from src.profile.schema import CandidateProfile
from src.resume_parser.extract_text import extract_text_from_pdf
from src.resume_parser.parse_resume import parse_resume

NOTICE_KEY = "profile_notice"


def _notify(kind: str, text: str) -> None:
    """Show a message after the page reruns (a rerun would erase a message shown now)."""
    st.session_state[NOTICE_KEY] = (kind, text)


def _build_profile(student_id: int, resume_id: int, text: str) -> bool:
    """Parse the resume text and save the profile. Returns True when a profile was saved."""
    with st.spinner("Crafty is organizing your profile..."):
        try:
            profile = parse_resume(text)
            save_profile(student_id, resume_id, profile.model_dump_json())
            return True
        except Exception as e:  # the parser reports LLM and validation problems as exceptions
            st.error(f"Resume parsing failed: {e}")
            return False


def _profile_card(saved: dict) -> None:
    profile = CandidateProfile.model_validate_json(saved["profile_json"])
    with st.container(border=True):
        st.subheader(profile.name)
        contact = " · ".join(x for x in (profile.email, profile.phone) if x)
        if contact:
            st.caption(contact)
        source = saved.get("file_name") or "your resume"
        st.caption(f"Built from {source} on {saved['created_at'][:16].replace('T', ' ')}")

        if profile.education:
            st.markdown("**Education**")
            for e in profile.education:
                extra = " · ".join(x for x in (e.year, e.score) if x)
                st.markdown(f"- {e.degree}, {e.institution}" + (f" ({extra})" if extra else ""))

        st.markdown("**Technical skills**")
        render_pills(profile.skills.technical, empty_text="No technical skills found in the resume.")
        if profile.skills.soft:
            st.markdown("**Soft skills**")
            render_pills(profile.skills.soft, variant="amber")

        if profile.projects:
            st.markdown("**Projects**")
            for p in profile.projects:
                tech = f" — {', '.join(p.technologies)}" if p.technologies else ""
                st.markdown(f"- **{p.title}**{tech}")
                if p.description:
                    st.caption(p.description)
        if profile.experience:
            st.markdown("**Experience**")
            for x in profile.experience:
                dur = f" ({x.duration})" if x.duration else ""
                st.markdown(f"- {x.role}, {x.organization}{dur}")
        if profile.certifications:
            st.markdown("**Certifications**")
            for c in profile.certifications:
                st.markdown(f"- {c}")


def _upload_form(student_id: int, upload_dir, button_label: str) -> None:
    with st.form("profile_form"):
        resume = st.file_uploader("Choose PDF resume", type=["pdf"])
        submitted = st.form_submit_button(button_label, type="primary", use_container_width=True)
    if not submitted:
        return
    if resume is None:
        st.error("Please upload your resume as a PDF.")
        return
    text = extract_text_from_pdf(resume)
    if not text:
        st.warning("No text found in this PDF. It may be a scanned image.")
        return
    if resume_exists(student_id, text):
        if latest_profile(student_id) is not None:
            st.info("This resume is already saved, and your profile is built from it.")
            return
        # saved earlier but never parsed: build the profile from the saved text
        saved_resume = latest_resume(student_id)
        if saved_resume and _build_profile(student_id, saved_resume["id"], saved_resume["raw_text"]):
            _notify("success", "Your structured profile is ready.")
            st.rerun()
        return
    saved_path = upload_dir / f"{student_id}_{resume.name}"
    saved_path.write_bytes(resume.getvalue())
    resume_id = save_resume(student_id, resume.name, str(saved_path), text)
    if _build_profile(student_id, resume_id, text):
        _notify("success", "Your resume was saved and your structured profile is ready.")
        st.rerun()
    else:
        st.warning("Your resume was saved, but the profile could not be built. "
                   "Press 'Build profile from my saved resume' to try again.")


def render_profile(student_id: int, user: dict, upload_dir, rows: list) -> None:
    notice = st.session_state.pop(NOTICE_KEY, None)
    if notice:
        getattr(st, notice[0])(notice[1])

    saved_profile = latest_profile(student_id)
    saved_resume = latest_resume(student_id)
    col_left, col_right = st.columns([1.35, 1], gap="large")

    with col_left:
        if saved_profile:
            _profile_card(saved_profile)
            with st.expander("Replace my resume"):
                st.caption("Uploading a new resume builds a new profile. Your internship scores "
                           "will then need a refresh in Opportunity Crafter.")
                _upload_form(student_id, upload_dir, "Upload & rebuild profile")
        elif saved_resume:
            with st.container(border=True):
                st.subheader("Build your profile")
                st.info(f"Your resume **{html.escape(saved_resume['file_name'] or 'resume')}** is saved, "
                        "but your profile has not been built yet.")
                if st.button("Build profile from my saved resume", type="primary", use_container_width=True):
                    if not (saved_resume["raw_text"] or "").strip():
                        st.warning("The saved resume has no readable text. Upload another PDF below.")
                    elif _build_profile(student_id, saved_resume["id"], saved_resume["raw_text"]):
                        _notify("success", "Your structured profile is ready.")
                        st.rerun()
            with st.expander("Upload a different resume"):
                _upload_form(student_id, upload_dir, "Upload & build profile")
        else:
            with st.container(border=True):
                st.subheader("Build your profile")
                st.caption("Upload a synthetic PDF resume. CraftMyCareer will organize the information "
                           "into a structured profile.")
                _upload_form(student_id, upload_dir, "Upload & build profile")

    with col_right:
        with st.container(border=True):
            st.subheader("Your account & resumes")
            st.markdown(f"**Name:** {user['name']}  \n**Email:** {user['email']}")
            st.divider()
            if any(row["file_name"] for row in rows):
                for row in rows:
                    if row["file_name"]:
                        st.markdown(f"📄 **{row['file_name']}**  \n*Uploaded: {row['uploaded_at'][:16]}*")
            else:
                st.info("Your resume collection is empty. Upload a sample resume to get started.")