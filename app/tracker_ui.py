"""Tab 7: application tracker (dashboard, reminders, add, filter, update, notes, documents)."""
from datetime import date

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
    """Keep a success message across st.rerun()."""
    st.session_state[FLASH_KEY] = message


def _show_problems(problems: list[str]) -> None:
    st.error("Not saved:\n" + "\n".join(f"- {p}" for p in problems))


def _students(rows) -> dict:
    # list_students() has one row per resume; keep one entry per student
    return {r["id"]: r["name"] for r in rows}


def _render_dashboard(apps: list[dict], today: date) -> None:
    d = dashboard(apps, today)
    c1, c2, c3 = st.columns(3)
    c1.metric("Total applications", d["total"])
    c2.metric("Active applications", d["active"])
    c3.metric("Upcoming deadlines (7 days)", d["upcoming_deadlines"])
    c4, c5, c6 = st.columns(3)
    c4.metric("Interviews scheduled", d["interviews_scheduled"])
    c5.metric("Offers received", d["offers"])
    c6.metric("Rejected", d["rejected"])


def _render_reminders(apps: list[dict], today: date) -> None:
    rems = reminders(apps, today)
    st.markdown("#### Reminders")
    if not rems:
        st.caption("Nothing due in the next 7 days.")
        return
    lines = []
    for r in rems:
        icon = LEVEL_ICONS.get(r.level) or REMINDER_ICONS.get(r.kind, "•")
        lines.append(f"- {icon} {r.message}")
    st.markdown("\n".join(lines))
    st.caption("🔴 today or tomorrow · 🟠 within 3 days · 🟡 within 7 days · "
               "⚠️ overdue · 📌 follow-up due · ⏳ no update for 14+ days")


def _render_add(student_id: int, today: date) -> None:
    with st.expander("➕ Add an internship to the tracker"):
        source = st.selectbox("Source", ["From the internship dataset", "Manual entry"],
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
                    "Internship", options=order,
                    format_func=lambda j: (f"[match {matched[j]}/100] " if j in matched else "")
                    + f"{j} | {jobs[j]['title']} | {jobs[j]['company']}",
                    key="trk_add_job",
                )
                company = title = location = description = ""
            else:
                job_id = None
                company = st.text_input("Company name", key="trk_add_company")
                title = st.text_input("Internship title", key="trk_add_title")
                location = st.text_input("Location (optional)", key="trk_add_location")
                description = st.text_area("Description (optional)", key="trk_add_description")
            status = st.selectbox("Status", STATUSES, key="trk_add_status")
            deadline = st.date_input("Application deadline (optional)", value=None,
                                     format="DD/MM/YYYY", key="trk_add_deadline")
            note = st.text_input("Note (optional)", key="trk_add_note")
            submitted = st.form_submit_button("Add to tracker")

        if submitted:
            try:
                if job_id:
                    store.add_from_job(student_id, jobs[job_id], status=status,
                                       note=note, deadline=deadline)
                else:
                    store.add_application(student_id, company, title, status=status, note=note,
                                          location=location, description=description,
                                          deadline=deadline)
                _flash("Internship added to the tracker.")
                st.rerun()
            except TrackerError as e:
                _show_problems(e.problems)


def _render_filters(apps: list[dict]) -> list[dict]:
    with st.expander("🔎 Search and filter"):
        c1, c2, c3 = st.columns(3)
        company = c1.text_input("Company contains", key="trk_f_company")
        role = c2.text_input("Role contains", key="trk_f_role")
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
        "ID": a["id"], "Company": a["company"], "Role": a["title"], "Status": a["status"],
        "Deadline": a["deadline"] or "", "Applied": a["applied_date"] or "",
        "Interview": (f"{a['interview_status']} {a['interview_date'] or ''}").strip()
        if a["interview_status"] != "Not scheduled" else "",
        "Updated": (a["updated_at"] or "")[:10],
    } for a in apps]
    st.dataframe(rows, hide_index=True, width="stretch")


def _render_documents(app_id: int) -> None:
    st.markdown("#### Resume and cover letter")
    found = False
    for kind, label in (("resume", "Tailored resume"), ("cover_letter", "Cover letter")):
        docs = store.list_documents(app_id, kind)
        if not docs:
            continue
        found = True
        latest = docs[0]
        with st.expander(f"{label} (saved {latest['created_at'][:16].replace('T', ' ')}, "
                         f"{len(docs)} version(s))"):
            st.text(latest["content"])
            st.download_button(f"Download {label.lower()}", data=latest["content"],
                               file_name=f"application_{app_id}_{kind}.txt", mime="text/plain",
                               key=f"trk_dl_{kind}_{app_id}")
    if not found:
        st.caption("No resume or cover letter saved yet. Generate one in tab 5 and use "
                   "“Save to tracker”.")


def _render_detail(app: dict, today: date) -> None:
    app_id = app["id"]
    st.markdown(f"### {app['title']} at {app['company']}")
    st.caption(" · ".join(x for x in (app["job_id"] or "manual entry", app["location"] or "",
                                      f"added {app['created_at'][:10]}") if x))
    if app["description"]:
        with st.expander("Description"):
            st.markdown(app["description"])

    with st.form(f"trk_update_{app_id}"):
        c1, c2 = st.columns(2)
        status = c1.selectbox("Status", STATUSES, index=STATUSES.index(app["status"]), key=f"trk_u_status_{app_id}")
        interview_status = c2.selectbox("Interview status", INTERVIEW_STATUSES,
                                        index=INTERVIEW_STATUSES.index(app["interview_status"]),
                                        key=f"trk_u_istatus_{app_id}")
        c3, c4, c5 = st.columns(3)
        applied = c3.date_input("Application date", value=parse_date(app["applied_date"]),
                                format="DD/MM/YYYY", key=f"trk_u_applied_{app_id}")
        deadline = c4.date_input("Deadline", value=parse_date(app["deadline"]), format="DD/MM/YYYY",
                                key=f"trk_u_deadline_{app_id}")
        interview_date = c5.date_input("Interview date", value=parse_date(app["interview_date"]),
                                       format="DD/MM/YYYY", key=f"trk_u_idate_{app_id}")
        c6, c7 = st.columns([1, 2])
        follow_up = c6.date_input("Follow-up date", value=parse_date(app["follow_up_date"]),
                                  format="DD/MM/YYYY", key=f"trk_u_fdate_{app_id}")
        follow_up_note = c7.text_input("Follow-up action", value=app["follow_up_note"] or "",
                                    key=f"trk_u_fnote_{app_id}")
        if st.form_submit_button("Save changes"):
            try:
                store.update_application(
                    app_id, today=today, status=status, interview_status=interview_status,
                    applied_date=applied, deadline=deadline, interview_date=interview_date,
                    follow_up_date=follow_up, follow_up_note=follow_up_note,
                )
                _flash("Changes saved.")
                st.rerun()
            except TrackerError as e:
                _show_problems(e.problems)

    with st.form(f"trk_note_{app_id}", clear_on_submit=True):
        note = st.text_area("Add a note", label_visibility="collapsed",
                            placeholder="Add a note (e.g. what the recruiter said)",
                            key=f"trk_note_text_{app_id}")
        if st.form_submit_button("Add note"):
            try:
                store.add_note(app_id, note)
                _flash("Note added.")
                st.rerun()
            except TrackerError as e:
                _show_problems(e.problems)

    _render_documents(app_id)

    st.markdown("#### History and notes")
    lines = []
    for e in reversed(store.list_events(app_id)):
        when = e["created_at"][:16].replace("T", " ")
        if e["kind"] == "status_change":
            text = f"Status: {e['old_status']} → {e['new_status']}"
        elif e["kind"] == "created":
            text = f"Added to tracker ({e['new_status']})"
        elif e["kind"] == "note":
            text = f"📝 {e['text']}"
        else:
            text = e["text"] or e["kind"]
        lines.append(f"- `{when}` {text}")
    st.markdown("\n".join(lines) or "No history yet.")

    confirm_key = f"trk_confirm_delete_{app_id}"
    if not st.session_state.get(confirm_key):
        if st.button("Delete this application", key=f"trk_delete_{app_id}"):
            st.session_state[confirm_key] = True
            st.rerun()
    else:
        st.warning("This deletes the application with its notes, history and saved documents.")
        c1, c2 = st.columns(2)
        if c1.button("Yes, delete", key=f"trk_delete_yes_{app_id}"):
            store.delete_application(app_id)
            st.session_state.pop(confirm_key, None)
            _flash("Application deleted.")
            st.rerun()
        if c2.button("Cancel", key=f"trk_delete_no_{app_id}"):
            st.session_state.pop(confirm_key, None)
            st.rerun()


def render_tracker(rows) -> None:
    st.subheader("Application tracker")
    message = st.session_state.pop(FLASH_KEY, None)
    if message:
        st.success(message)

    students = _students(rows)
    if not students:
        st.info("Save a profile first.")
        return
    student_id = st.selectbox("Student", options=list(students),
                              format_func=lambda i: f"{i} - {students[i]}", key="trk_student")
    today = date.today()
    apps = store.list_applications(student_id)

    _render_dashboard(apps, today)
    _render_reminders(apps, today)
    st.divider()
    _render_add(student_id, today)

    if not apps:
        st.info("No applications tracked yet. Add one above.")
        return

    shown = _render_filters(apps)
    st.markdown(f"#### Applications ({len(shown)} of {len(apps)})")
    if not shown:
        st.caption("No application matches the filters.")
        return
    _render_table(shown)

    labels = {a["id"]: f"{a['id']} | {a['title']} | {a['company']} | {a['status']}" for a in shown}
    app_id = st.selectbox("Open application", options=list(labels),
                          format_func=lambda i: labels[i], key="trk_open")
    st.divider()
    _render_detail(store.get_application(app_id), today)