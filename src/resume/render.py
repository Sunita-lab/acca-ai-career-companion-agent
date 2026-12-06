"""Assemble the tailored resume as plain text.

Education, experience and certifications are copied from the profile here, so the LLM
never writes them. Only the summary, skills order, project bullets and section order
come from the LLM output (after validation).
"""
from src.profile.schema import CandidateProfile
from src.resume.schema import TailoredApplication


def render_resume(profile: CandidateProfile, app: TailoredApplication) -> str:
    lines = [profile.name.upper()]
    contact = " | ".join(x for x in (profile.email, profile.phone) if x)
    if contact:
        lines.append(contact)

    for section in app.section_order:
        lines.append("")
        if section == "summary":
            lines += ["SUMMARY", app.summary]
        elif section == "skills":
            lines += ["SKILLS", ", ".join(app.skills)]
        elif section == "projects":
            lines.append("PROJECTS")
            for rp in app.projects:
                lines.append(rp.title)
                lines += [f"  - {b}" for b in rp.bullets]
        elif section == "education":
            lines.append("EDUCATION")
            for e in profile.education:
                extra = ", ".join(x for x in (e.year, e.score) if x)
                lines.append(f"{e.degree}, {e.institution}" + (f" ({extra})" if extra else ""))
        elif section == "experience":
            lines.append("EXPERIENCE")
            for x in profile.experience:
                head = f"{x.role}, {x.organization}" + (f" ({x.duration})" if x.duration else "")
                lines.append(head)
                if x.description:
                    lines.append(f"  {x.description}")
        elif section == "certifications":
            lines.append("CERTIFICATIONS")
            lines += [f"  - {c}" for c in profile.certifications]
    return "\n".join(lines)