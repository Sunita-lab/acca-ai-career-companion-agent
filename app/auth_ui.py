"""Login and sign-up page, and the account section of the sidebar."""
import streamlit as st

from src import auth
from src.auth import AuthError
from app.styles import render_hero

DEMO_WARNING = (
    "👋 **Demo workspace:** Please do not enter real personal details. Use a sample name, "
    "made-up email and a synthetic resume."
)


def render_auth_gate():
    """Show a welcoming, centered sign-in experience; return the logged-in user."""
    user = st.session_state.get("user")
    if user:
        return user

    # Keep the welcome screen focused: the workspace sidebar is only useful after login.
    st.markdown(
        """<style>
        section[data-testid="stSidebar"] {display:none;}
        .block-container {max-width:1120px !important;padding-top:1.1rem !important;padding-bottom:1.2rem !important;}
        </style>""",
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.08, 1], gap="large", vertical_alignment="center")
    with left:
        st.markdown(
            """<section class="cmc-auth-intro">
              <div class="cmc-auth-brand">
                <div class="cmc-auth-brand-mark">✦</div>
                <div><div class="cmc-auth-brand-name">CraftMyCareer</div>
                     <div class="cmc-auth-brand-tag">Shape your skills. Craft your future.</div></div>
              </div>
              <div class="cmc-auth-copy">
                <span class="cmc-auth-eyebrow">A LITTLE GUIDANCE. BIG POSSIBILITIES.</span>
                <h1>Your next chapter starts here.</h1>
                <p>Discover opportunities that fit, build the skills you need, and walk into your next interview with confidence.</p>
              </div>
              <div>
                <div class="cmc-auth-feature-row">
                  <span class="cmc-auth-feature">✦ Find your fit</span>
                  <span class="cmc-auth-feature">↗ Grow your skills</span>
                  <span class="cmc-auth-feature">✎ Shape your story</span>
                </div>
                <div class="cmc-auth-footer">And Crafty is here whenever you need a little direction.</div>
              </div>
            </section>""",
            unsafe_allow_html=True,
        )

    with right:
        with st.container(border=True):
            st.markdown('<div class="cmc-auth-form-title">Welcome aboard!</div>', unsafe_allow_html=True)
            st.markdown('<div class="cmc-auth-form-subtitle">Pick up where your career journey begins.</div>', unsafe_allow_html=True)
            tab_login, tab_signup = st.tabs(["Log in", "Create account"])

            with tab_login:
                with st.form("auth_login_form"):
                    email = st.text_input("Email", placeholder="student@example.com", key="auth_login_email")
                    password = st.text_input("Password", type="password", key="auth_login_password")
                    go = st.form_submit_button("Continue to CraftMyCareer →", type="primary", use_container_width=True)
                if go:
                    try:
                        st.session_state["user"] = auth.login(email, password)
                    except AuthError as e:
                        st.error(str(e))
                    else:
                        st.rerun()

            with tab_signup:
                with st.form("auth_signup_form"):
                    name = st.text_input("Your name (sample)", placeholder="e.g., Aarav Sharma", key="auth_su_name")
                    email = st.text_input("Email (sample)", placeholder="aarav@example.com", key="auth_su_email")
                    phone = st.text_input("Phone (optional)", key="auth_su_phone")
                    password = st.text_input(
                        f"Create password (at least {auth.MIN_PASSWORD_LENGTH} characters)",
                        type="password", key="auth_su_password",
                    )
                    confirm = st.text_input("Confirm password", type="password", key="auth_su_confirm")
                    go = st.form_submit_button("Create my workspace →", type="primary", use_container_width=True)
                if go:
                    if password != confirm:
                        st.error("The two passwords do not match.")
                    else:
                        try:
                            st.session_state["user"] = auth.sign_up(name, email, password, phone)
                        except AuthError as e:
                            st.error(str(e))
                        else:
                            st.rerun()

            st.markdown(
                '<div class="cmc-auth-note">👋 <strong>Demo workspace:</strong> Please use a sample name, made-up email and synthetic resume. Do not enter real personal details.</div>',
                unsafe_allow_html=True,
            )
    return None


def render_account_sidebar(user: dict, items: list[dict], next_step: str) -> None:
    with st.sidebar:
        st.markdown("#### Your career journey")
        for item in items:
            icon = "✅" if item["done"] else "○"
            st.markdown(f"{icon} {item['label']}")
        st.info(f"**Next step**\n\n{next_step}")
        st.divider()
        st.markdown(f"👤 **{user['name']}**")
        st.caption(user["email"])
        if st.button("Log out", key="auth_logout", use_container_width=True):
            st.session_state.clear()
            st.rerun()
