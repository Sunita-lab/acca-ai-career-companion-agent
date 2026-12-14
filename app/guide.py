"""Guide texts for the tabs and the progress checklist shown in the sidebar."""
from src.db import get_profile
from src.tracker import store

TAB_GUIDES = {
    "profile": "Start here: upload a PDF resume. ACCA reads it and builds your profile (skills, projects, "
               "education). Use a fake resume only.",
    "match": "Finds the internships that fit your profile. Run this before tabs 3 to 5, so that your matched "
             "internships are listed first there.",
    "gap": "Shows which required and preferred skills you are missing for one internship, and how to learn them.",
    "interview": "Interview questions of five types and a revision plan for one internship.",
    "resume": "A tailored resume and cover letter for one internship. Use “Save to tracker” to keep them with "
              "your application.",
    "chat": "Chat with the assistant: search and compare internships, ask about your skills or your tracker. "
            "It uses the same tools as the tabs.",
    "tracker": "Track your applications: status, deadlines, interviews, notes, and your saved resumes and "
               "cover letters.",
}


def progress(student_id: int, has_matches: bool) -> tuple[list[dict], str]:
    """Return (checklist items, next step) for one student. Only things that can be read from the database
    or from the matching result are listed."""
    has_profile = get_profile(student_id) is not None
    apps = store.list_applications(student_id)
    has_docs = any(store.list_documents(a["id"]) for a in apps)
    items = [
        {"label": "Resume uploaded and profile saved", "done": has_profile},
        {"label": "Matching internships found", "done": has_matches},
        {"label": "Resume and cover letter saved in the tracker", "done": has_docs},
        {"label": f"Applications tracked: {len(apps)}", "done": bool(apps)},
    ]
    if not has_profile:
        step = "Tab 1: upload your resume."
    elif not has_matches:
        step = "Tab 2: find matching internships."
    elif not has_docs:
        step = "Tab 5: tailor a resume and cover letter, then use “Save to tracker”."
    else:
        step = "Tab 7: check your deadlines and keep your applications up to date."
    return items, step