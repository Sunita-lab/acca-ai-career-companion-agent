"""Career assistant chat section of the Streamlit app.

Uses only widgets that already work in this app (selectbox, button, form, text_input,
expander, markdown, text, spinner, caption). The tracker tools can add and change applications;
their results are shown here and in tab 7. Long outputs (resume, cover letter, interview
questions) are shown exactly as the tools produced them; the assistant's text is a short
summary written by the LLM.
"""
import streamlit as st

from src.assistant.agent import respond
from src.assistant.session import Session
from src.db import get_profile
from src.matching.retrieve import load_jobs
from src.profile.schema import CandidateProfile

QUESTION_TYPES = [("technical", "Technical"), ("resume_based", "Resume-based"),
                  ("project_based", "Project-based"), ("role_specific", "Role-specific"), ("hr", "HR / general")]


def _pct(x):
    return "-" if x is None else f"{round(x * 100)}%"


def _job_line(r: dict) -> str:
    line = f"- **{r['job_id']}** {r['title']} | {r['company']} | {r['location']}"
    if "required_coverage" in r:
        line += f" | required skills covered: {_pct(r['required_coverage'])}"
        if r.get("missing_required"):
            line += f" | missing required: {', '.join(r['missing_required'])}"
    return line


def _render_board(b: dict) -> None:
    st.caption(f"Tracker: {b['total']} applications, {b['active']} active, {b['upcoming_deadlines']} deadlines "
               f"in the next 7 days, {b['interviews_scheduled']} interviews scheduled, {b['offers']} offers, "
               f"{b['rejected']} rejected.")


def _render_tracker_change(d: dict) -> None:
    if not d.get("ok"):
        st.markdown(f"**Tracker not changed:** {d['error']}")
        return
    a = d["application"]
    verb = "Added to the tracker" if d["action"] == "added" else "Tracker updated"
    line = f"**{verb}:** {a['title']} | {a['company']} | {a['job_id'] or 'manual entry'} | status: {a['status']}"
    if a["deadline"]:
        line += f" | deadline: {a['deadline']}"
    if a["interview_date"]:
        line += f" | interview: {a['interview_status']}, {a['interview_date']}"
    st.markdown(line)
    for field, (old, new) in (d.get("changed") or {}).items():
        st.markdown(f"- {field.replace('_', ' ')}: {old or '-'} \u2192 {new or '-'}")
    if d.get("note_added"):
        st.markdown("- a note was saved")
    st.caption("You can see and edit it in tab 7 (Application tracker).")


def render_result(result: dict) -> None:
    tool, d = result["tool"], result["data"]
    if tool in ("recommend_internships", "search_internships"):
        st.markdown("\n".join(_job_line(r) for r in d["internships"]) or "No internships found.")
        if d.get("how"):
            st.caption(d["how"])
        if d.get("weak_match"):
            st.caption("Weak match: the best result is below the search's confidence level, so these are only "
                       "the closest postings.")
    elif tool == "compare_jobs":
        lines = []
        for r in d["comparison"]:
            lines.append(_job_line(r) + f" | {r.get('duration') or '-'} | {r.get('stipend') or '-'}"
                         f" | preferred covered: {_pct(r['preferred_coverage'])}")
        st.markdown("\n".join(lines))
        st.caption("Coverage numbers come from the rule-based skill check, not from an AI score.")
    elif tool == "job_details":
        st.markdown(f"**{d['job_id']}** {d['title']} | {d['company']} | {d['location']} | "
                    f"{d.get('duration') or '-'} | {d.get('stipend') or '-'}")
        st.markdown(f"**Description:** {d['description']}")
        st.markdown("**Responsibilities:**\n" + "\n".join(f"- {x}" for x in d["responsibilities"]))
        st.markdown(f"**Required skills:** {', '.join(d['required_skills']) or '-'}")
        st.markdown(f"**Preferred skills:** {', '.join(d['preferred_skills']) or '-'}")
        st.markdown(f"**Qualifications:** {'; '.join(d['qualifications']) or '-'}")
        st.markdown(f"**Experience:** {d.get('experience_required') or '-'} | "
                    f"**Education:** {d.get('education_required') or '-'}")
    elif tool == "explain_match":
        m = d["match"]
        st.markdown(f"**AI match score: {m['score']}/100** for {d['job']['job_id']} {d['job']['title']}")
        st.markdown(f"**Matched skills:** {', '.join(m['matched_skills']) or '-'}")
        st.markdown(f"**Missing skills:** {', '.join(m['missing_skills']) or '-'}")
        st.markdown(f"**Why:** {m['reasoning']}")
    elif tool == "skill_gap":
        st.markdown(f"**Skill gap for {d['job']['job_id']} {d['job']['title']}** "
                    f"(required skills covered: {_pct(d['required_coverage'])})")
        st.markdown(f"**Summary:** {d['summary']}")
        for g in d["gaps"]:
            with st.expander(f"{g['priority']}. {g['skill']} ({g['importance']})"):
                st.markdown(f"**Why it matters:** {g['why_it_matters']}")
                st.markdown("**How to learn it:**\n" + "\n".join(
                    f"{n}. {s}" for n, s in enumerate(g["learning_steps"], 1)))
                st.markdown(f"**Project idea:** {g['project_idea']}")
        if d["partly_demonstrated"]:
            st.markdown("**Listed in your skills but not shown in any project:** " + ", ".join(d["partly_demonstrated"]))
    elif tool == "interview_prep":
        st.markdown(f"**Interview preparation for {d['job']['job_id']} {d['job']['title']}**")
        for qtype, label in QUESTION_TYPES:
            qs = [q for q in d["questions"] if q["type"] == qtype]
            if qs:
                with st.expander(f"{label} questions ({len(qs)})"):
                    for n, q in enumerate(qs, 1):
                        st.markdown(f"**{n}. [{q['difficulty']}] {q['question']}**")
                        st.markdown(f"Prepare: {q['prep_tip']}")
        st.markdown("**Topics to revise:**\n" + "\n".join(
            f"- **{t['topic']}** ({t['reason'].replace('_', ' ')}): {t['why']}" for t in d["revise_topics"]))
        st.markdown(f"**Strategy:** {d['strategy']}")
    elif tool == "tailor_application":
        st.markdown(f"**Tailored application for {d['job']['job_id']} {d['job']['title']}** "
                    "(review it before sending; only facts from your profile are used)")
        st.markdown("**Resume**")
        st.text(d["resume_text"])
        st.markdown("**Cover letter**")
        st.text(d["cover_letter"])
    elif tool in ("track_internship", "update_application"):
        _render_tracker_change(d)
    elif tool == "list_applications":
        if not d["applications"]:
            st.markdown("No applications in the tracker match.")
        for a in d["applications"]:
            line = f"- **{a['job_id'] or 'manual'}** {a['title']} | {a['company']} | {a['status']}"
            if a["deadline"]:
                line += f" | deadline {a['deadline']}"
            if a["interview_date"]:
                line += f" | interview {a['interview_date']}"
            st.markdown(line)
        if d["count"] > d["shown"]:
            st.caption(f"Showing {d['shown']} of {d['count']}. Open tab 7 for the full list.")
        _render_board(d["dashboard"])
    elif tool == "upcoming_reminders":
        st.markdown("\n".join(f"- {r['message']}" for r in d["reminders"]) or "Nothing is due in the next 7 days.")
        _render_board(d["dashboard"])


def _render_turns(turns: list[dict]) -> None:
    for t in turns:
        st.markdown(f"**You:** {t['user']}")
        st.markdown(f"**Assistant:** {t['answer']}")
        for r in t["results"]:
            render_result(r)
        if t["problems"]:
            st.caption("The answer check found problems that could not be fixed: " + "; ".join(t["problems"]))
        st.divider()


def render_assistant(rows):
    st.subheader("Career assistant")
    names = {r["id"]: r["name"] for r in rows}
    ready = [i for i in names if get_profile(i) is not None]
    if not ready:
        st.info("Save a profile with a parsed resume first.")
        return

    student_id = st.selectbox("Student", options=ready, format_func=lambda i: f"{i} - {names[i]}", key="as_student")
    new_chat = st.button("Start a new chat", key="as_new")
    chat = st.session_state.get("as_chat")
    if chat is None or chat["student_id"] != student_id or new_chat:
        profile = CandidateProfile.model_validate_json(get_profile(student_id)["profile_json"])
        chat = {"student_id": student_id, "session": Session(profile=profile, jobs=load_jobs(), student_id=student_id),
                "turns": []}
        st.session_state["as_chat"] = chat

    history = st.container()
    with st.form("as_form", clear_on_submit=True):
        msg = st.text_input("Ask about internships, skill gaps, interviews or your application")
        sent = st.form_submit_button("Send")
    st.caption("Each message uses 2 to 4 AI calls. Try: 'Which internships suit me?', then "
               "'Why is the second one a good match?', 'What am I missing for it?', "
               "'Give me interview questions', 'Tailor my resume for it', 'Add the second one to my tracker', "
               "'What deadlines do I have?'.")
    if sent and msg.strip():
        with st.spinner("Thinking (this may take a minute)..."):
            turn = respond(msg.strip(), chat["session"])
        chat["turns"].append({"user": msg.strip(), "answer": turn.answer,
                              "results": turn.results, "problems": turn.problems})
    with history:
        _render_turns(chat["turns"])