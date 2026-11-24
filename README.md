# ACCA: AI Career Companion Agent

**AI Career Companion Agent for Internship Matching and Interview Preparation**

ACCA is a multi-agent AI system that understands a student's resume, matches them with suitable internships, finds their skill gaps, and helps them prepare for applications and interviews.

---

## Problem Statement

Students applying for internships often do not know which internships fit their skills, which skills they are missing, or how to practise for interviews. ACCA builds a structured profile from the student's resume and uses specialised AI agents, backed by a job-posting knowledge base (RAG), to guide the student end to end.

---

## System Architecture (v1)

```mermaid
flowchart TD
    UI["Student Interface (Streamlit)"] --> API["Backend / API Layer (FastAPI)"]
    API --> UP["Resume Upload and Storage"]
    UP --> PARSE["Resume Parsing Module (PDF text + LLM)"]
    PARSE --> PROFILE["Candidate Profile (structured JSON)"]
    PROFILE --> DB[("Database (SQLite)")]
    JOBS["Job-Posting Knowledge Base"] --> RAG["RAG Pipeline (Embeddings + Vector Store)"]
    PROFILE --> AGENTS["AI Agent Layer"]
    RAG --> AGENTS
    AGENTS <--> LLM["LLM API"]
    AGENTS --> TRACK["Application Tracking Module"]
    TRACK --> DB
    AGENTS --> API
```

### Components

| Component | Responsibility |
|---|---|
| Student Interface | Profile creation, resume upload, viewing matches and feedback |
| Backend / API Layer | Connects the UI with parsing, database, RAG and agents |
| Resume Upload and Storage | Accepts resumes and stores files with metadata |
| Resume Parsing Module | Extracts text and converts it to structured data using an LLM |
| Candidate Profile | Structured record of skills, education, experience, projects |
| Database | Stores profiles, resume metadata and application tracking data |
| Job-Posting Knowledge Base | Internship listings, cleaned and embedded |
| RAG Pipeline | Retrieves the most relevant internships for a profile |
| AI Agent Layer | Specialised agents that reason over the profile and retrieved jobs |
| LLM | Used for extraction, reasoning and generation |
| Application Tracking Module | Tracks applied, shortlisted and rejected internships |

### Data Flow

Resume upload → text extraction → LLM-based structured extraction → validated candidate profile → used by the agents.

---

## Agent Roles

| Agent | Responsibility |
|---|---|
| Job-Resume Matching Agent | Matches the profile with internship postings and ranks them |
| Skill Gap Agent | Lists missing skills for a target role with learning suggestions |
| Resume Agent | Reviews the resume and suggests improvements |
| Cover Letter Agent | Generates a tailored cover letter for a selected internship |
| Interview Agent | Runs mock interviews, asks follow-ups, scores answers |
| Career Assistant | Main conversational entry point that routes requests to the right agent |

---

## Tech Stack (proposed)

| Layer | Tool |
|---|---|
| Frontend | Streamlit |
| Backend | FastAPI |
| Database | SQLite |
| Data validation | Pydantic |
| Resume text extraction | pdfplumber / PyMuPDF |
| Structured extraction | LLM with JSON output |
| Embeddings | Sentence-Transformers |
| Vector store | ChromaDB / FAISS |
| Agent orchestration | Custom tool-calling loop, then LangGraph |
| LLM | Gemini API (to be finalised) |
| Version control | Git + GitHub |

---

---

## Milestone 1 Status

| Task | Status | Where |
|---|---|---|
| M1.1 Research | Done | `docs/research-notes.md` |
| M1.2 System architecture | Done | This README (v1) |
| M1.3 Student profile, resume upload, metadata storage | Done | `app/main.py`, `src/db.py` |
| M1.4 LLM resume parsing into a structured profile | Done | `src/llm.py`, `src/resume_parser/`, `src/profile/schema.py` |

### What is implemented

Resume upload (PDF) -> text extraction (pdfplumber) -> LLM extraction (Gemini, JSON output) -> Pydantic validation with retry on invalid output -> candidate profile saved in SQLite.

- `ask_llm()` in `src/llm.py` is the single place for LLM calls, with retry and a fallback model.
- The parser validates the LLM output against the `CandidateProfile` schema and retries with the validation error as feedback.

### Parser evaluation

`scripts/generate_resumes.py` creates synthetic resumes (single and two-column layouts) with ground-truth JSON. `scripts/test_parser.py` compares parser output with the ground truth.

On 5 synthetic resumes, name, email and phone matched exactly, and F1 for skills, projects, experience and education was 1.00 (the match is on skill names, project titles, organisation names and institute names).

Limitations: the resumes are clean and synthetic, and there is no baseline yet, so this is a sanity check and not a measure of real-world accuracy. Next steps are harder layouts (tables, icons, odd formatting) and a regex baseline to compare against.

### Design notes

- In Milestone 1 the Streamlit app calls the modules in `src/` directly. The FastAPI layer from the architecture is planned for Milestone 2; the logic is already in separate functions so endpoints can wrap it.
- Only synthetic resumes are used (`data/resumes/`). Real resumes are not uploaded, because the repo is public and free-tier prompts may be used by the provider.

## Milestone 2 Status: Internship Knowledge Base and Job-Resume Matching

All four M2 tasks are implemented and evaluated. **The internship postings are synthetic** (generated with Gemini, fictional companies); no real postings or real resumes are used.

### M2.1 Internship dataset
- 180 postings generated across 12 domains (ML/AI, Data Science, Data Analytics, Web Frontend, Web Backend, Full Stack, Mobile App, DevOps/Cloud, Cybersecurity, UI/UX Design, QA/Testing, Product/Business Analyst).
- Schema (`src/jobs/schema.py`): job_id, title, company, location, duration, stipend, description, responsibilities, required_skills, preferred_skills, qualifications, experience_required, education_required, domain.
- `scripts/clean_jobs.py` removes invalid, incomplete, irrelevant (not an internship) and duplicate postings. **180 raw, 171 kept**, 9 removed as "not an internship". Product/Business Analyst has only 8 postings (other domains have 13-15).
- Files: `data/jobs/jobs_raw.json`, `data/jobs/jobs_clean.json`, `data/jobs/cleaning_report.json`.

### M2.2 RAG pipeline
Each posting is split into 3 chunks (overview, responsibilities, skills), so 171 postings give 513 chunks. Each chunk starts with the job title and company so it can be understood on its own.

| RAG step | Implementation |
|---|---|
| Knowledge base | 171 cleaned internship postings |
| Chunking | `src/rag/chunking.py` (3 section-wise chunks per posting) |
| Embedding | `src/rag/embed.py`, Gemini `gemini-embedding-001`, 768 dimensions |
| Vector store | ChromaDB (persistent, cosine), built by `scripts/build_index.py` |
| Retrieval | `src/rag/search.py` (best chunk score per job) |
| Generation | `src/matching/score.py`: the LLM scores each retrieved job against the profile |

Natural-language queries were tested with `scripts/test_search.py` (ML, React in Bangalore, remote data analytics, penetration testing, UI/UX). Top results were from the matching domain, with cosine similarity of about 0.71-0.78.

### M2.3 Job-Resume Matching Agent
1. Build a search query from the student's structured profile (`src/matching/retrieve.py`).
2. Retrieve the top 10 jobs from ChromaDB.
3. Gemini scores each job from 0 to 100 using a fixed rubric: required skills 50, preferred skills 10, projects and experience 25, education and experience level 15. It also returns matched skills, missing skills and reasoning.
4. Output is validated with Pydantic (`MatchResult`); invalid output is sent back to the model for a retry. Rate-limit (429) and overload (503) errors are retried after a wait.
5. Jobs are scored in parallel and ranked from highest to lowest (`src/matching/agent.py`). The Streamlit app has a "Find matching internships" section for saved profiles.

LLM calls go through `ask_llm()` (primary model with a fallback model).

### M2.4 Evaluation
**Setup.** 5 synthetic student profiles (ML, Frontend, Data Analytics, Cybersecurity, UI/UX) in `data/eval/profiles.json`. Ground truth is a **rule-based proxy**: a job is relevant if its domain is one of the profile's expected domains and at least 2 of the student's skills appear in the job's required or preferred skills. Relevant jobs per profile: 16, 18, 23, 5 and 10.

**Retrieval and ranking (top-5).** Keyword = BM25 baseline, Emb = Gemini embeddings + ChromaDB, Emb+LLM = embeddings, then LLM scoring and re-ranking of the top 10.

| Profile | P@5 Keyword | P@5 Emb | P@5 Emb+LLM | R@5 Keyword | R@5 Emb | R@5 Emb+LLM |
|---|---|---|---|---|---|---|
| P1 ML | 1.00 | 1.00 | 1.00 | 0.31 | 0.31 | 0.31 |
| P2 Frontend | 0.60 | 0.80 | 1.00 | 0.17 | 0.22 | 0.28 |
| P3 Data Analytics | 0.80 | 0.60 | 1.00 | 0.17 | 0.13 | 0.22 |
| P4 Cybersecurity | 0.80 | 0.80 | 0.80 | 0.80 | 0.80 | 0.80 |
| P5 UI/UX | 0.80 | 1.00 | 1.00 | 0.40 | 0.50 | 0.50 |
| **Average** | **0.80** | **0.84** | **0.96** | **0.37** | **0.39** | **0.42** |

Recall@5 is capped by the number of relevant jobs (for example, P1 has 16, so the maximum is 5/16 = 0.31).

**Match-score consistency.** The same profile and jobs were scored 3 times at temperature 0 (top-5 jobs of P1 and P4).

| Profile | Avg score range | Max range | Jobs with identical scores | Same top-5 order |
|---|---|---|---|---|
| P1 ML | 4.8 | 8 | 1 of 5 | No |
| P4 Cybersecurity | 2.4 | 7 | 3 of 5 | No |

Scores are not fully repeatable: small score changes can swap jobs that are close in score, including the top-1 job.

**Skill matching accuracy** (LLM matched/missing skills vs. the student's actual skills, over all 50 scored jobs):

| Matching rule | Precision | Recall | F1 | False "missing" rate |
|---|---|---|---|---|
| Strict (exact name after normalising) | 0.95 | 1.00 | 0.97 | 0.01 |
| Lenient (token subset, e.g. React vs React.js) | 0.98 | 0.97 | 0.98 | 0.06 |

**Reasoning quality.** 10 explanations (the highest and lowest scored job of each profile) were rated from 1 to 5 by Claude Sonnet 5.5 acting as an LLM judge (different from the Gemini model that wrote them).

| | Accuracy | Score consistency | Clarity |
|---|---|---|---|
| All 10 | 4.5 | 4.1 | 3.9 |
| Top-scored | 4.6 | 4.6 | 4.0 |
| Lowest-scored | 4.4 | 3.6 | 3.8 |

Main weakness: the points quoted in an explanation sometimes do not add up to the score (for example, JOB-048: 20 + 0 + 15 + 10 = 45, but the score was 30), and a few skills the student has were reported as missing.

### Limitations
- Synthetic postings and synthetic profiles; real postings are messier.
- Ground truth is rule-based (skill overlap), not manually curated, and the LLM also scores skills, so the proxy favours it. Only 5 profiles, so differences of one job (0.04 precision) are small.
- Skill names in profiles P2, P4 and P5 were standardised to the dataset's naming (for example React.js, HTML5) after the first ground truth gave too few relevant jobs. Real resumes will use more varied names, so real-world accuracy is likely lower.
- LLM scores vary between runs (see consistency table). Possible causes: model randomness or the fallback model being used for some calls; this was not logged.
- Reasoning ratings come from a single AI judge on 10 samples.
- Gemini free-tier rate limits (requests per minute and per day) slow down the evaluation scripts.

### Future work
- Reduce score variance: compute the skill-coverage part of the score in code and let the LLM handle only the rest; or average several runs.
- Add skill-name normalisation (aliases) to retrieval and scoring.
- Database-level duplicate protection (UNIQUE email, resume content hash).
- Replace the synthetic postings with real data (the schema, cleaning, indexing and agent code stay the same).

### Reproduce
```
python scripts/generate_jobs.py
python scripts/clean_jobs.py
python scripts/build_index.py
python scripts/test_search.py
python scripts/build_ground_truth.py
python scripts/eval_retrieval.py
python scripts/eval_matching.py
python scripts/eval_consistency.py
python scripts/eval_skills.py
python scripts/eval_reasoning.py summarize
python -m streamlit run app/main.py
```

### Run locally

```bash
python -m pip install -r requirements.txt
cp .env.example .env        # add your Gemini API key
python -m streamlit run app/main.py
```

**Author:** Sunita Satpathy| Infosys Springboard Intern
