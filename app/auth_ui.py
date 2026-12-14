"""Login and sign-up page, and the account part of the sidebar.

Widgets used: st.tabs, st.form, st.text_input (also type="password"), st.form_submit_button, st.button,
st.sidebar, st.markdown, st.caption, st.warning, st.error, st.rerun, st.session_state.
"""
import streamlit as st

from src import auth
from src.auth import AuthError

DEMO_WARNING = ("This is a demo project. Please do not enter real personal information: use a made-up "
                "name and email, and a fake resume.")


def render_auth_gate():
    """Return the logged-in user (a dict), or None after showing the login and sign-up forms."""
    user = st.session_state.get("user")
    if user:
        return user
    st.warning(DEMO_WARNING)
    tab_login, tab_signup = st.tabs(["Log in", "Sign up"])
    with tab_login:
        with st.form("auth_login_form"):
            email = st.text_input("Email", key="auth_login_email")
            password = st.text_input("Password", type="password", key="auth_login_password")
            go = st.form_submit_button("Log in")
        if go:
            try:
                st.session_state["user"] = auth.login(email, password)
            except AuthError as e:
                st.error(str(e))
            else:
                st.rerun()
    with tab_signup:
        with st.form("auth_signup_form"):
            name = st.text_input("Full name (made up)", key="auth_su_name")
            email = st.text_input("Email (made up)", key="auth_su_email")
            phone = st.text_input("Phone (optional)", key="auth_su_phone")
            password = st.text_input(f"Password (at least {auth.MIN_PASSWORD_LENGTH} characters)",
                                     type="password", key="auth_su_password")
            confirm = st.text_input("Repeat the password", type="password", key="auth_su_confirm")
            go = st.form_submit_button("Create account")
        if go:
            if password != confirm:
                st.error("The two passwords are not the same.")
            else:
                try:
                    st.session_state["user"] = auth.sign_up(name, email, password, phone)
                except AuthError as e:
                    st.error(str(e))
                else:
                    st.rerun()
    return None


def render_account_sidebar(user: dict, items: list[dict], next_step: str) -> None:
    with st.sidebar:
        st.markdown(f"**Logged in as** {user['name']}")
        st.caption(user["email"])
        if st.button("Log out", key="auth_logout"):
            st.session_state.clear()   # also removes this person's results from the session
            st.rerun()
        st.divider()
        st.markdown("**Your progress**")
        st.markdown("\n".join(f"- {'✅' if i['done'] else '⬜'} {i['label']}" for i in items))
        st.caption(f"Next step: {next_step}")