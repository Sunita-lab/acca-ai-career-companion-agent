"""CraftMyCareer page guidance and the career-journey checklist."""
from src.db import get_profile
from src.tracker import store

TAB_GUIDES = {
    "profile": "Build your starting profile. Upload a synthetic PDF resume and let CraftMyCareer organize your skills, projects and education.",
    "match": "Explore internships that align with your skills and projects. Your strongest matches will also be available in other Crafters.",
    "gap": "Understand your skill coverage, spot missing requirements and create a practical learning roadmap.",
    "interview": "Prepare for your target role with tailored questions, answer guidance and focused revision topics.",
    "resume": "Create a role-specific resume and cover letter using only the facts in your profile. Review both before saving.",
    "chat": "Meet Crafty, your AI career companion. Explore roles, compare opportunities, understand skill gaps and manage your application journey.",
    "tracker": "Keep your internship journey organized with application stages, deadlines, interviews, notes and saved documents.",
}


def progress(student_id: int, has_matches: bool) -> tuple[list[dict], str]:
    """Return (checklist items, next step) for one student."""
    has_profile = get_profile(student_id) is not None
    apps = store.list_applications(student_id)
    has_docs = any(store.list_documents(a["id"]) for a in apps)
    items = [
        {"label": "Profile & resume ready", "done": has_profile},
        {"label": "Opportunities explored", "done": has_matches},
        {"label": "Application documents saved", "done": has_docs},
        {"label": f"Applications tracked ({len(apps)})", "done": bool(apps)},
    ]
    if not has_profile:
        step = "Start with Profile Crafter and upload a synthetic resume."
    elif not has_matches:
        step = "Open Opportunity Crafter to discover relevant internships."
    elif not has_docs:
        step = "Use Resume Crafter to tailor and save your application documents."
    else:
        step = "Visit Application Tracker to review upcoming deadlines."
    return items, step
