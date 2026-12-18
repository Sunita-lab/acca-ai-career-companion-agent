"""CraftMyCareer: a colorful, focused AI career workspace with Crafty."""
import sys
from pathlib import Path

# Hosting on Linux may ship an old sqlite3; ChromaDB needs a newer one (see requirements.txt).
try:
    import pysqlite3
    sys.modules["sqlite3"] = sys.modules.pop("pysqlite3")
except ImportError:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import datetime

import streamlit as st

from src.db import init_db, save_resume, list_students, save_profile, resume_exists, get_profile
from src.resume_parser.parse_resume import parse_resume
from src.resume_parser.extract_text import extract_text_from_pdf
from src.profile.schema import CandidateProfile
from src.matching import store as match_store
from src.matching.agent import match_profile
from src.seed import seed_demo_users
from app.styles import inject_custom_css, render_hero
from app.skill_gap_ui import render_skill_gap
from app.skill_gap_extras_ui import render_skill_gap_extras
from app.interview_ui import render_interview
from app.resume_ui import render_resume
from app.assistant_ui import render_assistant
from app.tracker_ui import render_tracker
from app.auth_ui import render_auth_gate, render_account_sidebar
from app.guide import TAB_GUIDES, progress

st.set_page_config(
    page_title="CraftMyCareer — Shape your future",
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"

init_db()
seed_demo_users()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

user = render_auth_gate()
if user is None:
    st.stop()

student_id = user["student_id"]


def my_rows():
    return [row for row in list_students() if row["id"] == student_id]


rows = my_rows()


def restore_saved_matches():
    """Load the latest saved matching run into the session when this session has none for the student."""
    state = st.session_state.get("match_results")
    if state and state[0] == student_id:
        return
    saved = match_store.load_latest(student_id)
    if saved:
        st.session_state["match_results"] = (student_id, saved["results"])
        st.session_state["match_meta"] = {"student_id": student_id, "created_at": saved["created_at"],
                                          "fingerprint": saved["fingerprint"]}


restore_saved_matches()

# ---------------- Workspace navigation ----------------
NAV = {
    "🏠 Home": "home",
    "👤 Profile Crafter": "profile",
    "🎯 Opportunity Crafter": "opportunity",
    "🌱 Skill Crafter": "skill",
    "📄 Resume Crafter": "resume",
    "🎤 Interview Crafter": "interview",
    "✨ Crafty": "crafty",
    "📌 Application Tracker": "tracker",
}

NAV_OPTIONS = list(NAV)
st.session_state.setdefault("workspace_nav", NAV_OPTIONS[0])


def _set_workspace_page(target: str) -> None:
    """Set the sidebar navigation selection from the in-page step controls."""
    st.session_state["workspace_nav"] = target


with st.sidebar:
    st.markdown(
        '<div class="cmc-brand"><div class="cmc-brand-mark">✦</div>'
        '<div><div class="cmc-brand-name">CraftMyCareer</div>'
        '<div class="cmc-brand-tag">Shape your skills. Craft your future.</div></div></div>',
        unsafe_allow_html=True,
    )
    st.divider()
    st.caption("YOUR WORKSPACE")
    nav = st.radio(
        "Workspace", options=NAV_OPTIONS, label_visibility="collapsed", key="workspace_nav"
    )
    st.divider()

page = NAV[nav]
nav_index = NAV_OPTIONS.index(nav)


def render_step_navigation(location: str = "top") -> None:
    """Offer contextual previous/next navigation on every workspace page."""
    prev_col, middle_col, next_col = st.columns([1.35, 2.2, 1.35], vertical_alignment="center")
    with prev_col:
        if nav_index > 0:
            st.button(
                f"← {NAV_OPTIONS[nav_index - 1].split(' ', 1)[1]}",
                key=f"nav_prev_{location}_{nav_index}", use_container_width=True,
                on_click=_set_workspace_page, args=(NAV_OPTIONS[nav_index - 1],),
            )
        else:
            st.caption(" ")
    with middle_col:
        st.markdown(
            f'<div style="text-align:center;color:#77758A;font-size:.76rem;font-weight:750;letter-spacing:.06em;">'
            f'STEP {nav_index + 1:02d} OF {len(NAV_OPTIONS):02d}</div>',
            unsafe_allow_html=True,
        )
        st.progress((nav_index + 1) / len(NAV_OPTIONS))
    with next_col:
        if nav_index < len(NAV_OPTIONS) - 1:
            st.button(
                f"{NAV_OPTIONS[nav_index + 1].split(' ', 1)[1]} →",
                key=f"nav_next_{location}_{nav_index}", use_container_width=True,
                type="primary", on_click=_set_workspace_page,
                args=(NAV_OPTIONS[nav_index + 1],),
            )
        else:
            st.caption(" ")


render_step_navigation("top")

# ---------------- Home Dashboard ----------------
if page == "home":
    from src.tracker import store as tracker_store
    from src.tracker.logic import dashboard as tracker_dashboard
    from datetime import date
    import html as _html

    _items, _next_step = progress(student_id, has_matches=bool(
        st.session_state.get("match_results") and st.session_state["match_results"][0] == student_id
    ))
    _done = sum(1 for item in _items if item["done"])
    _pct = round((_done / len(_items)) * 100) if _items else 0
    _apps = tracker_store.list_applications(student_id)
    _stats = tracker_dashboard(_apps, date.today())
    _has_profile = bool(_items and _items[0]["done"])
    _has_matches = bool(_items and _items[1]["done"])
    _has_docs = bool(_items and _items[2]["done"])
    if not _has_profile:
        _target, _action = "profile", "Build your profile"
    elif not _has_matches:
        _target, _action = "opportunity", "Explore opportunities"
    elif not _has_docs:
        _target, _action = "resume", "Prepare your application"
    else:
        _target, _action = "tracker", "Review your applications"

    _safe_name = _html.escape(str(user.get("name", "there")).split()[0])
    st.markdown(
        f'<section class="cmc-home-welcome cmc-animate-in">'
        f'<div class="cmc-home-eyebrow">YOUR CAREER WORKSPACE</div>'
        f'<h1>Welcome back, {_safe_name} <span>✦</span></h1>'
        f'<p>Let’s shape your skills and craft your next opportunity.</p>'
        f'<div class="cmc-home-crafty">✨ Crafty is ready to help you take the next step.</div>'
        f'</section>', unsafe_allow_html=True,
    )

    st.markdown("### Your career at a glance")
    _metric_data = [
        ("Applications", _stats.get("total", 0), "#6547D9", "#F0EBFF", "↗"),
        ("In progress", _stats.get("active", 0), "#16865F", "#E7F6F0", "◷"),
        ("Interviews", _stats.get("interviews_scheduled", 0), "#B77B19", "#FFF4DF", "▣"),
        ("Offers", _stats.get("offers", 0), "#C34E6B", "#FCEBF0", "✦"),
    ]
    _metric_cols = st.columns(4, gap="medium")
    for _col, (_label, _value, _color, _bg, _symbol) in zip(_metric_cols, _metric_data):
        _col.markdown(
            f'<div class="cmc-home-metric cmc-animate-in" style="--metric-color:{_color};--metric-bg:{_bg}">'
            f'<div class="cmc-home-metric-icon">{_symbol}</div>'
            f'<div class="cmc-home-metric-value">{int(_value or 0)}</div>'
            f'<div class="cmc-home-metric-label">{_label}</div></div>',
            unsafe_allow_html=True,
        )

    _left, _right = st.columns([1.12, 1], gap="large")
    with _left:
        with st.container(border=True):
            st.markdown("#### Your career journey")
            st.markdown(
                f'<div class="cmc-progress-heading"><span>{_done} of {len(_items)} milestones complete</span>'
                f'<strong>{_pct}%</strong></div><div class="cmc-progress-track"><div class="cmc-progress-fill" style="width:{_pct}%"></div></div>',
                unsafe_allow_html=True,
            )
            for _item in _items:
                _mark = "✓" if _item["done"] else "○"
                _cls = "is-done" if _item["done"] else "is-pending"
                st.markdown(f'<div class="cmc-checklist-row {_cls}"><span>{_mark}</span>{_html.escape(_item["label"])}</div>', unsafe_allow_html=True)
    with _right:
        with st.container(border=True):
            st.markdown("#### Your next best step")
            st.markdown(f'<div class="cmc-next-step"><div class="cmc-next-step-icon">✦</div><div>{_html.escape(_next_step)}</div></div>', unsafe_allow_html=True)
            st.button(
                f"{_action} →", key="home_next_action", type="primary",
                use_container_width=True, on_click=_set_workspace_page,
                args=(next(label for label, target in NAV.items() if target == _target),),
            )
            st.caption("Small, consistent steps make your career journey easier to manage.")

    st.markdown("### Continue exploring")
    _quick = [
        ("Profile Crafter", "Organize your skills and experience", "profile", "👤"),
        ("Opportunity Crafter", "Find internships that fit", "opportunity", "🎯"),
        ("Skill Crafter", "Spot gaps and plan what to learn", "skill", "🌱"),
        ("Crafty", "Ask for guidance whenever you need it", "crafty", "✨"),
    ]
    _quick_cols = st.columns(4, gap="small")
    for _col, (_title, _desc, _dest, _emoji) in zip(_quick_cols, _quick):
        with _col:
            st.markdown(f'<div class="cmc-quick-card"><div>{_emoji}</div><strong>{_title}</strong><span>{_desc}</span></div>', unsafe_allow_html=True)
            st.button(
                f"Open {_title}", key=f"home_open_{_dest}", use_container_width=True,
                on_click=_set_workspace_page,
                args=(next(label for label, target in NAV.items() if target == _dest),),
            )

    if _apps:
        st.markdown("### Recent applications")
        _recent = sorted(_apps, key=lambda a: (a.get("updated_at") or a.get("created_at") or ""), reverse=True)[:3]
        for _app in _recent:
            _c1, _c2 = st.columns([3, 1], vertical_alignment="center")
            _c1.markdown(f'**{_html.escape(str(_app["title"]))}**  <span class="cmc-muted-inline">at {_html.escape(str(_app["company"]))}</span>', unsafe_allow_html=True)
            _c2.markdown(f'<span class="cmc-status-pill">{_html.escape(str(_app["status"]))}</span>', unsafe_allow_html=True)
        st.button(
            "View all applications →", key="home_all_apps",
            on_click=_set_workspace_page,
            args=(next(label for label, target in NAV.items() if target == "tracker"),),
        )

# ---------------- Profile Crafter ----------------
elif page == "profile":
    render_hero("Profile Crafter", TAB_GUIDES["profile"], badge="02 · YOUR FOUNDATION", accent="profile")
    col_left, col_right = st.columns([1.35, 1], gap="large")

    with col_left:
        with st.container(border=True):
            st.subheader("Build your profile")
            st.caption("Upload a synthetic PDF resume. CraftMyCareer will organize the information into a structured profile.")
            with st.form("profile_form"):
                resume = st.file_uploader("Choose PDF resume", type=["pdf"])
                submitted = st.form_submit_button("Upload & build profile", type="primary", use_container_width=True)

            if submitted:
                if resume is None:
                    st.error("Please upload your resume as a PDF.")
                else:
                    text = extract_text_from_pdf(resume)
                    if not text:
                        st.warning("No text found in this PDF. It may be a scanned image.")
                    if resume_exists(student_id, text):
                        st.info("This resume is already saved in your profile.")
                    else:
                        saved_path = UPLOAD_DIR / f"{student_id}_{resume.name}"
                        saved_path.write_bytes(resume.getvalue())
                        resume_id = save_resume(student_id, resume.name, str(saved_path), text)
                        st.success("Resume uploaded successfully.")
                        if text:
                            with st.spinner("Crafty is organizing your profile..."):
                                try:
                                    profile = parse_resume(text)
                                    save_profile(student_id, resume_id, profile.model_dump_json())
                                    st.success("Your structured profile is ready.")
                                    with st.expander("View structured profile"):
                                        st.json(profile.model_dump())
                                except Exception as e:
                                    st.error(f"Resume parsing failed: {e}")
                    with st.expander("Preview extracted text"):
                        st.text(text[:3000])

    with col_right:
        with st.container(border=True):
            st.subheader("Your account & resumes")
            st.markdown(f"**Name:** {user['name']}  \n**Email:** {user['email']}")
            st.divider()
            saved_rows = my_rows()
            if any(row["file_name"] for row in saved_rows):
                for row in saved_rows:
                    if row["file_name"]:
                        st.markdown(f"📄 **{row['file_name']}**  \n*Uploaded: {row['uploaded_at'][:16]}*")
            else:
                st.info("Your resume collection is empty. Upload a sample resume to get started.")

# ---------------- Opportunity Crafter ----------------
elif page == "opportunity":
    render_hero("Opportunity Crafter", TAB_GUIDES["match"], badge="03 · FIND YOUR FIT", accent="opportunity")
    student_names = {row["id"]: row["name"] for row in rows}

    if not student_names:
        st.info("Start with Profile Crafter and save a profile first.")
    else:
        with st.container(border=True):
            col_sel, col_btn = st.columns([2.2, 1], vertical_alignment="bottom")
            with col_sel:
                chosen_id = st.selectbox(
                    "Choose a profile", options=list(student_names.keys()),
                    format_func=lambda i: f"{student_names[i]} · Profile {i}",
                )
            with col_btn:
                _has_saved = bool(st.session_state.get("match_results")
                                  and st.session_state["match_results"][0] == chosen_id)
                run_match = st.button("🔄 Refresh scores" if _has_saved else "✨ Find my opportunities",
                                      type="primary", use_container_width=True)

        if run_match:
            saved = get_profile(chosen_id)
            if saved is None:
                st.warning("No parsed profile found yet. Upload and parse a resume in Profile Crafter first.")
            else:
                profile = CandidateProfile.model_validate_json(saved["profile_json"])
                with st.spinner("Crafty is comparing your profile with internship requirements..."):
                    try:
                        _results = match_profile(profile, k=10)
                        st.session_state["match_results"] = (chosen_id, _results)
                        try:
                            _created = match_store.save_run(chosen_id, saved["profile_json"], _results)
                            st.session_state["match_meta"] = {
                                "student_id": chosen_id, "created_at": _created,
                                "fingerprint": match_store.fingerprint(saved["profile_json"])}
                        except Exception as save_error:
                            st.session_state.pop("match_meta", None)
                            st.warning(f"The results are shown but could not be saved: {save_error}")
                    except Exception as e:
                        st.error(f"Matching failed: {e}")

        state = st.session_state.get("match_results")
        if state and state[0] == chosen_id:
            st.markdown(f"#### Your top {len(state[1])} opportunities")
            _meta = st.session_state.get("match_meta")
            if _meta and _meta["student_id"] == chosen_id:
                _when = datetime.fromisoformat(_meta["created_at"]).strftime("%d %b %Y, %H:%M UTC")
                st.caption(f"Scored on {_when}. Refreshing scores asks the AI again, so the numbers "
                           "and the order can change a little.")
                _current = get_profile(chosen_id)
                if _current and match_store.fingerprint(_current["profile_json"]) != _meta["fingerprint"]:
                    st.warning("Your profile changed after these scores were made. "
                               "Press Refresh scores to score the new profile.")
            for rank, item in enumerate(state[1], 1):
                job, match = item["job"], item["match"]
                score_icon = "🟢" if match.score >= 75 else ("🟡" if match.score >= 50 else "🟠")
                title = f"{rank}. {score_icon} {match.score}/100 · {job['title']} at {job['company']} ({job['location']})"
                with st.expander(title, expanded=(rank == 1)):
                    c1, c2 = st.columns(2)
                    c1.markdown(f"✅ **Skills matched:** {', '.join(match.matched_skills) or '-'}")
                    c2.markdown(f"🧩 **Skills to build:** {', '.join(match.missing_skills) or '-'}")
                    st.markdown(f"**Crafty's match insight:** {match.reasoning}")
                    st.caption(
                        f"Opportunity ID: {job['job_id']} · Duration: {job.get('duration', '-')} · "
                        f"Stipend: {job.get('stipend', '-')} · Retrieval similarity: {item['job']['retrieval_score']}"
                    )

# ---------------- Skill Crafter ----------------
elif page == "skill":
    render_hero("Skill Crafter", TAB_GUIDES["gap"], badge="04 · GROW WITH PURPOSE", accent="skill")
    render_skill_gap(rows)
    st.divider()
    st.markdown("#### More readiness checks")
    st.caption("Review experience and qualification requirements for the selected opportunity.")
    render_skill_gap_extras()

# ---------------- Resume Crafter ----------------
elif page == "resume":
    render_hero("Resume Crafter", TAB_GUIDES["resume"], badge="05 · MAKE YOUR STORY COUNT", accent="resume")
    render_resume(rows)

# ---------------- Interview Crafter ----------------
elif page == "interview":
    render_hero("Interview Crafter", TAB_GUIDES["interview"], badge="06 · PRACTICE WITH PURPOSE", accent="interview")
    render_interview(rows)

# ---------------- Crafty ----------------
elif page == "crafty":
    render_hero("Meet Crafty", TAB_GUIDES["chat"], badge="07 · YOUR AI CAREER COMPANION", accent="crafty")
    render_assistant(rows)

# ---------------- Application Tracker ----------------
elif page == "tracker":
    render_hero("Application Tracker", TAB_GUIDES["tracker"], badge="08 · KEEP YOUR MOMENTUM", accent="tracker")
    render_tracker(rows)

# Keep navigation available after long pages as well as at the top.
st.divider()
render_step_navigation("bottom")

# ---------------- Account & Career Journey ----------------
_state = st.session_state.get("match_results")
_items, _next_step = progress(student_id, has_matches=bool(_state and _state[0] == student_id))
render_account_sidebar(user, _items, _next_step)