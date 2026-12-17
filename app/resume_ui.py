"""Resume and cover letter studio: editable, formatted, downloadable materials."""
from io import BytesIO
import re
import zipfile
from xml.etree import ElementTree as ET

import streamlit as st

from app.common import pick_student_and_job
from app.styles import render_crafty_tip
from src.assistant.agent import LLM_MESSAGES
from src.llm import LLMError
from src.resume.agent import ApplicationError, tailor_application
from src.tracker import store
from src.tracker.store import TrackerError


# Common resume section names. Formatting is applied only at display/export time;
# the generated wording and underlying saved text remain unchanged.
SECTION_HEADINGS = {
    "summary", "professional summary", "career objective", "objective",
    "education", "academic background", "projects", "project experience",
    "experience", "work experience", "internship experience", "skills",
    "technical skills", "certifications", "certificates", "achievements",
    "awards", "publications", "positions of responsibility", "extracurricular activities",
    "languages", "relevant coursework", "contact", "contact information",
}


def _normalise_heading(line: str) -> str:
    value = re.sub(r"^\s*(?:\d+[.)]\s*)", "", line.strip())
    value = value.rstrip(": ").strip().lower()
    return value


def _is_heading(line: str) -> bool:
    return _normalise_heading(line) in SECTION_HEADINGS


def _render_formatted_text(text: str, key: str) -> None:
    """Render editable content with clear section hierarchy below the editor."""
    lines = text.splitlines()
    rendered = []
    for line in lines:
        safe = line.strip()
        if not safe:
            rendered.append("")
        elif _is_heading(safe):
            rendered.append(f"\n### {safe.rstrip(':')}\n")
        elif re.match(r"^\s*(?:[-•*]|\d+[.)])\s+", safe):
            rendered.append(re.sub(r"^\s*[-•*]\s+", "- ", safe))
        else:
            rendered.append(safe)
    st.markdown("\n".join(rendered), unsafe_allow_html=False)


def _docx_bytes(title: str, content: str) -> bytes:
    """Create a minimal, valid DOCX using only Python's standard library."""
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    ET.register_namespace("w", ns)
    q = lambda name: f"{{{ns}}}{name}"
    document = ET.Element(q("document"))
    body = ET.SubElement(document, q("body"))

    title_p = ET.SubElement(body, q("p"))
    title_ppr = ET.SubElement(title_p, q("pPr"))
    title_style = ET.SubElement(title_ppr, q("pStyle"))
    title_style.set(q("val"), "Title")
    title_run = ET.SubElement(title_p, q("r"))
    title_rpr = ET.SubElement(title_run, q("rPr"))
    ET.SubElement(title_rpr, q("b"))
    title_text = ET.SubElement(title_run, q("t"))
    title_text.text = title

    for raw in content.splitlines():
        line = raw.strip()
        paragraph = ET.SubElement(body, q("p"))
        if not line:
            continue
        if _is_heading(line):
            ppr = ET.SubElement(paragraph, q("pPr"))
            style = ET.SubElement(ppr, q("pStyle"))
            style.set(q("val"), "Heading1")
            run = ET.SubElement(paragraph, q("r"))
            rpr = ET.SubElement(run, q("rPr"))
            ET.SubElement(rpr, q("b"))
            text_node = ET.SubElement(run, q("t"))
            text_node.text = line.rstrip(":")
        else:
            bullet = re.match(r"^\s*[-•*]\s+(.*)$", line)
            numbered = re.match(r"^\s*\d+[.)]\s+(.*)$", line)
            text_value = bullet.group(1) if bullet else (numbered.group(1) if numbered else line)
            run = ET.SubElement(paragraph, q("r"))
            text_node = ET.SubElement(run, q("t"))
            text_node.text = text_value
            if text_value[:1].isspace() or text_value[-1:].isspace():
                text_node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    sect = ET.SubElement(body, q("sectPr"))
    ET.SubElement(sect, q("pgSz"), {q("w"): "12240", q("h"): "15840"})
    ET.SubElement(sect, q("pgMar"), {q("top"): "1080", q("right"): "1080", q("bottom"): "1080", q("left"): "1080"})

    content_types = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>'''
    rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>'''
    styles = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{ns}">
<w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/><w:rPr><w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:rPr><w:b/><w:sz w:val="32"/><w:color w:val="6547D9"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="25"/><w:color w:val="5143C6"/></w:rPr></w:style>
</w:styles>'''
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", ET.tostring(document, encoding="utf-8", xml_declaration=True))
        archive.writestr("word/styles.xml", styles)
    return buffer.getvalue()


def _download_controls(resume_text: str, letter_text: str, tag: str) -> None:
    st.markdown("**Download your documents**")
    d1, d2, d3, d4 = st.columns(4)
    d1.download_button("⬇️ Resume · DOCX", _docx_bytes("Tailored Resume", resume_text),
                       file_name=f"tailored_resume_{tag}.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                       key=f"rs_resume_docx_{tag}", use_container_width=True)
    d2.download_button("Resume · TXT", resume_text, file_name=f"tailored_resume_{tag}.txt",
                       mime="text/plain", key=f"rs_resume_txt_{tag}", use_container_width=True)
    d3.download_button("⬇️ Cover Letter · DOCX", _docx_bytes("Tailored Cover Letter", letter_text),
                       file_name=f"cover_letter_{tag}.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                       key=f"rs_letter_docx_{tag}", use_container_width=True)
    d4.download_button("Cover Letter · TXT", letter_text, file_name=f"cover_letter_{tag}.txt",
                       mime="text/plain", key=f"rs_letter_txt_{tag}", use_container_width=True)


def render_resume(rows):
    render_crafty_tip(
        "I only reorder your real skills and highlight matching projects—zero fake claims. "
        "Review and tweak both documents side-by-side, download them, then save them to your Application Tracker!"
    )
    with st.container(border=True):
        picked = pick_student_and_job(rows, "rs")
        if picked is None:
            return
        student_id, job_id, profile, job = picked
        key = (student_id, job_id)
        run_btn = st.button("✍️ Create tailored documents", type="primary", key="rs_run")

    if run_btn:
        with st.spinner("Crafty is tailoring your resume and cover letter..."):
            try:
                run = tailor_application(profile, job)
                st.session_state["rs_result"] = (key, run.resume_text, run.app.cover_letter, run.attempts)
            except LLMError as e:
                st.error(LLM_MESSAGES.get(e.category, f"AI request failed: {e}"))
            except ApplicationError as e:
                st.error(f"Validation failed after 3 tries: {e.problems}")
            except Exception as e:  # noqa: BLE001
                st.error(f"Unexpected error: {e}")

    state = st.session_state.get("rs_result")
    if state and state[0] == key:
        tag = f"{student_id}_{job_id}"
        col_res, col_cov = st.columns(2, gap="large")

        with col_res:
            with st.container(border=True):
                st.subheader("📄 Tailored Resume")
                st.caption("Editable — refine any bullet point before saving.")
                st.text_area("Resume text", value=state[1], height=350, key=f"rs_resume_{tag}", label_visibility="collapsed")
                with st.expander("Preview formatted resume", expanded=True):
                    _render_formatted_text(st.session_state.get(f"rs_resume_{tag}", state[1]), f"rs_preview_{tag}")

        with col_cov:
            with st.container(border=True):
                st.subheader("✉️ Tailored Cover Letter")
                st.caption("Editable — customize the opening or closing tone.")
                st.text_area("Cover letter text", value=state[2], height=350, key=f"rs_letter_{tag}", label_visibility="collapsed")
                with st.expander("Preview formatted cover letter", expanded=True):
                    _render_formatted_text(st.session_state.get(f"rs_letter_{tag}", state[2]), f"rs_letter_preview_{tag}")

        resume_text = st.session_state.get(f"rs_resume_{tag}", state[1])
        letter_text = st.session_state.get(f"rs_letter_{tag}", state[2])
        with st.container(border=True):
            _download_controls(resume_text, letter_text, tag)
            st.divider()
            c_info, c_save = st.columns([2.2, 1], vertical_alignment="center")
            existing = store.find_application(student_id, job_id)
            if existing:
                c_info.info(f"Already tracked (Application #{existing}). Saving creates a new document version.")
            else:
                c_info.markdown("Ready? Save both documents to your **Application Tracker** as *Planning to apply*.")
            if c_save.button("📌 Save to Application Tracker", type="primary", key=f"rs_save_{tag}", use_container_width=True):
                try:
                    app_id, created = store.save_application_documents(student_id, job, resume_text, letter_text)
                    if created:
                        st.success(f"Added to Application Tracker & saved documents (Application #{app_id})!")
                    else:
                        st.success(f"Saved as a new document version (Application #{app_id})!")
                except TrackerError as e:
                    st.error("Not saved: " + "; ".join(e.problems))
            st.caption(f"Strictly grounded in your profile facts · AI calls used: {state[3]}")
