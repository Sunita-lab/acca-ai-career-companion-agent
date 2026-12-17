"""Application Tracker: a compact dashboard for applications and follow-ups."""
from datetime import date
import html

import streamlit as st

from src.matching.retrieve import load_jobs
from src.tracker import store
from src.tracker.logic import (
    INTERVIEW_STATUSES, STATUSES, dashboard, filter_apps, parse_date, reminders,
)
from src.tracker.store import TrackerError

FLASH_KEY = "tracker_flash"
REMINDER_ICONS = {
    "overdue_deadline": "⚠️", "interview_passed": "⚠️",
    "follow_up": "📌", "stale": "⏳",
}
LEVEL_ICONS = {1: "🔴", 3: "🟠", 7: "🟡"}
STATUS_FILTERS = ["All", "Active only", "Completed only", *STATUSES]


def _flash(message: str) -> None:
    st.session_state[FLASH_KEY] = message


def _show_problems(problems: list[str]) -> None:
    st.error("Not saved:\n" + "\n".join(f"- {p}" for p in problems))


def _students(rows) -> dict:
    return {r["id"]: r["name"] for r in rows}


def _render_dashboard(apps: list[dict], today: date) -> None:
    """Show four color-coded essentials; detailed breakdown lives below."""
    d = dashboard(apps, today)
    metrics = [
        ("Applications", d["total"], "#6547D9", "#F0EBFF", "↗"),
        ("In progress", d["active"], "#16865F", "#E7F6F0", "◷"),
        ("Interviews", d["interviews_scheduled"], "#B77B19", "#FFF4DF", "▣"),
        ("Offers", d["offers"], "#C34E6B", "#FCEBF0", "✦"),
    ]
    cols = st.columns(4, gap="medium")
    for col, (label, value, color, bg, symbol) in zip(cols, metrics):
        col.markdown(
            f'<div class="cmc-tracker-metric cmc-animate-in" style="--metric-color:{color};--metric-bg:{bg}">'
            f'<div class="cmc-tracker-metric-top"><span>{symbol}</span><small>{label}</small></div>'
            f'<div class="cmc-tracker-metric-value">{int(value or 0)}</div></div>',
            unsafe_allow_html=True,
        )


def _render_pipeline(apps: list[dict]) -> None:
    groups = [
        ("Planning", {"Saved", "Planning to apply"}),
        ("In progress", {"Applied", "Application under review", "Shortlisted"}),
        ("Interviews", {"Interview scheduled", "Interview completed"}),
        ("Closed", {"Offer received", "Rejected", "Withdrawn"}),
    ]
    counts = {name: sum(a["status"] in statuses for a in apps) for name, statuses in groups}
    st.markdown("#### Application pipeline")
    cols = st.columns(4, gap="small")
    for col, (name, _) in zip(cols, groups):
        with col:
            with st.container(border=True):
                st.caption(name)
                st.markdown(f"<div style='font-size:1.65rem;font-weight:800;color:#29263C'>{counts[name]}</div>",
                            unsafe_allow_html=True)


def _render_reminders(apps: list[dict], today: date) -> None:
    rems = reminders(apps, today)
    st.markdown("#### Upcoming reminders")
    if not rems:
        st.success("You're all caught up. Nothing due in the next 7 days.")
        return
    for reminder in rems[:6]:
        icon = LEVEL_ICONS.get(reminder.level) or REMINDER_ICONS.get(reminder.kind, "•")
        st.markdown(f"{icon} {reminder.message}")
    if len(rems) > 6:
        st.caption(f"And {len(rems) - 6} more reminders.")
    st.caption("🔴 today/tomorrow · 🟠 within 3 days · 🟡 within 7 days · ⚠️ overdue")


def _render_add(student_id: int, today: date) -> None:
    with st.expander("＋ Add an opportunity", expanded=False):
        source = st.radio("Add from", ["From the internship dataset", "Manual entry"], horizontal=True,
                          key="trk_add_source")
        jobs = load_jobs() if source.startswith("From") else {}
        matched = {}
        mstate = st.session_state.get("match_results")
        if mstate and mstate[0] == student_id:
            matched = {it["job"]["job_id"]: it["match"].score for it in mstate[1]}
        order = list(matched) + sorted(j for j in jobs if j not in matched)

        with st.form("trk_add_form", clear_on_submit=True):
            if jobs:
                job_id = st.selectbox(
                    "Choose internship", options=order,
                    format_func=lambda j: (f"{matched[j]}/100 match · " if j in matched else "")
                    + f"{jobs[j]['title']} · {jobs[j]['company']}",
                    key="trk_add_job",
                )
                company = title = location = description = ""
            else:
                job_id = None
                c1, c2 = st.columns(2)
                company = c1.text_input("Company name", key="trk_add_company")
                title = c2.text_input("Internship title", key="trk_add_title")
                location = st.text_input("Location (optional)", key="trk_add_location")
                description = st.text_area("Description (optional)", key="trk_add_description")
            c1, c2 = st.columns(2)
            status = c1.selectbox("Initial status", STATUSES, key="trk_add_status")
            deadline = c2.date_input("Application deadline (optional)", value=None,
                                     format="DD/MM/YYYY", key="trk_add_deadline")
            note = st.text_input("Note (optional)", key="trk_add_note")
            submitted = st.form_submit_button("Add to tracker", type="primary", use_container_width=True)

        if submitted:
            try:
                if job_id:
                    store.add_from_job(student_id, jobs[job_id], status=status,
                                       note=note, deadline=deadline)
                else:
                    store.add_application(student_id, company, title, status=status, note=note,
                                          location=location, description=description,
                                          deadline=deadline)
                _flash("Opportunity added to your tracker.")
                st.rerun()
            except TrackerError as e:
                _show_problems(e.problems)


def _render_filters(apps: list[dict]) -> list[dict]:
    with st.expander("Filter applications", expanded=False):
        c1, c2, c3 = st.columns(3)
        company = c1.text_input("Company", key="trk_f_company")
        role = c2.text_input("Role", key="trk_f_role")
        status_choice = c3.selectbox("Status", STATUS_FILTERS, key="trk_f_status")
        c4, c5, c6, c7 = st.columns(4)
        dl_from = c4.date_input("Deadline from", value=None, format="DD/MM/YYYY", key="trk_f_dl_from")
        dl_to = c5.date_input("Deadline to", value=None, format="DD/MM/YYYY", key="trk_f_dl_to")
        ap_from = c6.date_input("Applied from", value=None, format="DD/MM/YYYY", key="trk_f_ap_from")
        ap_to = c7.date_input("Applied to", value=None, format="DD/MM/YYYY", key="trk_f_ap_to")
    active = {"Active only": True, "Completed only": False}.get(status_choice)
    statuses = [status_choice] if status_choice in STATUSES else None
    return filter_apps(apps, company=company, role=role, statuses=statuses,
                       deadline_from=dl_from, deadline_to=dl_to,
                       applied_from=ap_from, applied_to=ap_to, active=active)


def _render_table(apps: list[dict]) -> None:
    rows = [{
        "Company": a["company"], "Role": a["title"], "Status": a["status"],
        "Deadline": a["deadline"] or "—", "Applied": a["applied_date"] or "—",
        "Interview": (f"{a['interview_status']} · {a['interview_date'] or ''}").strip()
        if a["interview_status"] != "Not scheduled" else "—",
        "Updated": (a["updated_at"] or "")[:10],
    } for a in apps]
    st.dataframe(rows, hide_index=True, width="stretch")


def _render_documents(app_id: int) -> None:
    st.markdown("#### Saved documents")
    found = False
    for kind, label in (("resume", "Tailored resume"), ("cover_letter", "Cover letter")):
        docs = store.list_documents(app_id, kind)
        if not docs:
            continue
        found = True
        latest = docs[0]
        with st.expander(f"{label} · {len(docs)} version(s)"):
            st.caption(f"Latest saved: {latest['created_at'][:16].replace('T', ' ')}")
            st.text(latest["content"])
            st.download_button(f"Download {label.lower()}", data=latest["content"],
                               file_name=f"application_{app_id}_{kind}.txt", mime="text/plain",
                               key=f"trk_dl_{kind}_{app_id}", use_container_width=True)
    if not found:
        st.caption("No documents saved yet. Create them in Resume Crafter and save them here.")


def _render_detail(app: dict, today: date) -> None:
    app_id = app["id"]
    st.markdown(f"### {app['title']} · {app['company']}")
    st.caption(" · ".join(x for x in (app["job_id"] or "Manual entry", app["location"] or "",
                                      f"Added {app['created_at'][:10]}") if x))

    left, right = st.columns([1.15, 1], gap="large")
    with left:
        if app["description"]:
            with st.expander("Opportunity description"):
                st.markdown(app["description"])
        st.markdown("#### Update application")
        with st.form(f"trk_update_{app_id}"):
            c1, c2 = st.columns(2)
            status = c1.selectbox("Application status", STATUSES,
                                  index=STATUSES.index(app["status"]), key=f"trk_u_status_{app_id}")
            interview_status = c2.selectbox("Interview status", INTERVIEW_STATUSES,
                                            index=INTERVIEW_STATUSES.index(app["interview_status"]),
                                            key=f"trk_u_istatus_{app_id}")
            c3, c4 = st.columns(2)
            applied = c3.date_input("Application date", value=parse_date(app["applied_date"]),
                                    format="DD/MM/YYYY", key=f"trk_u_applied_{app_id}")
            deadline = c4.date_input("Deadline", value=parse_date(app["deadline"]),
                                     format="DD/MM/YYYY", key=f"trk_u_deadline_{app_id}")
            c5, c6 = st.columns(2)
            interview_date = c5.date_input("Interview date", value=parse_date(app["interview_date"]),
                                           format="DD/MM/YYYY", key=f"trk_u_idate_{app_id}")
            follow_up = c6.date_input("Follow-up date", value=parse_date(app["follow_up_date"]),
                                      format="DD/MM/YYYY", key=f"trk_u_fdate_{app_id}")
            follow_up_note = st.text_input("Follow-up action", value=app["follow_up_note"] or "",
                                           key=f"trk_u_fnote_{app_id}")
            if st.form_submit_button("Save changes", type="primary", use_container_width=True):
                try:
                    store.update_application(
                        app_id, today=today, status=status, interview_status=interview_status,
                        applied_date=applied, deadline=deadline, interview_date=interview_date,
                        follow_up_date=follow_up, follow_up_note=follow_up_note,
                    )
                    _flash("Application updated.")
                    st.rerun()
                except TrackerError as e:
                    _show_problems(e.problems)

        confirm_key = f"trk_confirm_delete_{app_id}"
        if not st.session_state.get(confirm_key):
            if st.button("Delete application", key=f"trk_delete_{app_id}"):
                st.session_state[confirm_key] = True
                st.rerun()
        else:
            st.warning("This also deletes the application's notes, history and saved documents.")
            c1, c2 = st.columns(2)
            if c1.button("Yes, delete", key=f"trk_delete_yes_{app_id}", type="primary"):
                store.delete_application(app_id)
                st.session_state.pop(confirm_key, None)
                _flash("Application deleted.")
                st.rerun()
            if c2.button("Cancel", key=f"trk_delete_no_{app_id}"):
                st.session_state.pop(confirm_key, None)
                st.rerun()

    with right:
        st.markdown("#### Notes")
        with st.form(f"trk_note_{app_id}", clear_on_submit=True):
            note = st.text_area("Add a note", placeholder="Recruiter update, next step, or anything to remember",
                                key=f"trk_note_text_{app_id}", height=105)
            if st.form_submit_button("Add note", use_container_width=True):
                try:
                    store.add_note(app_id, note)
                    _flash("Note added.")
                    st.rerun()
                except TrackerError as e:
                    _show_problems(e.problems)
        _render_documents(app_id)
        st.markdown("#### Activity history")
        events = list(reversed(store.list_events(app_id)))
        if not events:
            st.caption("No activity yet.")
        else:
            for event in events[:10]:
                when = event["created_at"][:16].replace("T", " ")
                if event["kind"] == "status_change":
                    detail = f"{event['old_status']} → {event['new_status']}"
                elif event["kind"] == "created":
                    detail = f"Added · {event['new_status']}"
                elif event["kind"] == "note":
                    detail = event["text"]
                else:
                    detail = event["text"] or event["kind"]
                st.markdown(f"**{when}**  \n{detail}")


def render_tracker(rows) -> None:
    message = st.session_state.pop(FLASH_KEY, None)
    if message:
        st.success(message)

    students = _students(rows)
    if not students:
        st.info("Save a profile in Profile Crafter before tracking opportunities.")
        return

    student_id = st.selectbox("Profile", options=list(students),
                              format_func=lambda i: students[i], key="trk_student")
    today = date.today()
    apps = store.list_applications(student_id)

    _render_dashboard(apps, today)

    # Keep the first screen focused on action and urgency, not the entire history.
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        with st.container(border=True):
            _render_reminders(apps, today)
    with right:
        with st.container(border=True):
            st.markdown("#### Quick actions")
            st.caption("Add an internship to your personal pipeline.")
            _render_add(student_id, today)

    if apps:
        st.markdown("#### Recent applications")
        recent = sorted(apps, key=lambda a: (a.get("updated_at") or a.get("created_at") or ""), reverse=True)[:3]
        for app in recent:
            c1, c2 = st.columns([3, 1], vertical_alignment="center")
            c1.markdown(f"**{app['title']}**  \n*{app['company']}*")
            c2.markdown(f'<span class="cmc-status-pill">{html.escape(str(app["status"]))}</span>', unsafe_allow_html=True)

    with st.expander("▤  View all applications, filters & history", expanded=False):
        _render_pipeline(apps)
        st.markdown("#### All applications")
        if not apps:
            st.info("Your tracker is empty. Add your first opportunity using Quick actions.")
            return

        shown = _render_filters(apps)
        st.caption(f"Showing {len(shown)} of {len(apps)} applications")
        if not shown:
            st.info("No applications match these filters. Try clearing a filter.")
            return

        with st.container(border=True):
            _render_table(shown)
            labels = {a["id"]: f"{a['title']} · {a['company']} · {a['status']}" for a in shown}
            app_id = st.selectbox("Open application details", options=list(labels),
                                  format_func=lambda i: labels[i], key="trk_open")

        st.markdown("### Application workspace")
        with st.container(border=True):
            _render_detail(store.get_application(app_id), today)
