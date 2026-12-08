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

## Milestone 3 Status: Skill Gap, Application Materials, Interview Preparation and Career Assistant

All four M3 agents are implemented and tested. Quality ratings (AI judge and manual spot-checks) are still in progress and are marked **pending** below. **Everything runs on synthetic data** (synthetic resumes and synthetic internship postings); no real personal data is used.

| Task | Status | Where |
|---|---|---|
| M3.1 Skill Gap Analysis Agent | Done (quality ratings pending) | `src/skill_gap/`, `app/skill_gap_ui.py`, `app/skill_gap_extras_ui.py` |
| M3.2 Resume and Cover Letter Customization Agent | Done, light version (text is editable, no AI refine) | `src/resume/`, `app/resume_ui.py` |
| M3.3 Interview Preparation Agent | Done (mock interview not built) | `src/interview/`, `app/interview_ui.py` |
| M3.4 Conversational Career Assistant | Done (evaluation partial) | `src/assistant/`, `app/assistant_ui.py` |
| Shared: reliable LLM calls | Done | `src/llm.py` |

**App layout.** The Streamlit app (`app/main.py`) has six tabs: Profile, Matching, Skill gap, Interview prep, Resume & cover letter, and Career assistant. The Interview and Resume tabs let the student pick a target internship (internships from the student's matching results are listed first) and run the agent; the Career assistant calls the same agents as tools.

### How the M3 agents work together

```mermaid
flowchart TD
    CHAT["Chat section (Streamlit)"] --> LOOP["Assistant loop (max 3 steps)"]
    MEM["Session memory: profile, selected job, last list, history"] <--> LOOP
    LOOP --> ROUTER["Router: LLM picks a tool, code validates, retry on error"]
    ROUTER -->|"tool and args"| TOOLS["Tools"]
    TOOLS --> T1["search, recommend, compare, job details (no AI score)"]
    TOOLS --> T2["explain_match: Job-Resume Matching Agent (M2)"]
    TOOLS --> T3["skill_gap: Skill Gap Agent"]
    TOOLS --> T4["interview_prep: Interview Agent"]
    TOOLS --> T5["tailor_application: Resume and Cover Letter Agent"]
    TOOLS -->|"result"| LOOP
    LOOP --> ANS["Answer written by the LLM, job ids checked in code"]
    KB[("Internship knowledge base (RAG, M2)")] --> T1
    KB --> T2
    KB --> T3
    KB --> T4
    KB --> T5
```

Every LLM agent in M3 follows the same pattern: **the LLM proposes, code validates, and the problems are fed back to the LLM for up to 3 attempts.** Facts that code can compute (skill gaps, coverage, which projects exist, which job ids exist) are computed in code, not by the LLM. Long outputs (resume, cover letter, interview questions) are shown by the app exactly as the agents produced them; the assistant does not rewrite them.

### Reliable LLM calls (`src/llm.py`)
All LLM calls still go through `ask_llm()`. In M2 the retry logic lived only in the matching code; now it is central:
- Errors are classified (`rate_limit`, `daily_quota`, `unavailable`, `timeout`, `fatal`, `unknown`).
- Rate limits, busy servers and timeouts are retried with a growing wait (up to 3 attempts per model); a daily-quota error, an unknown error or an empty answer goes straight to the fallback model; a bad request raises at once.
- A 30 second timeout per call, and an `LLMError` with a category, so the app can show a clear message instead of freezing.
- During the M3 evaluations Gemini returned "high demand" (503) four times; `ask_llm()` retried and every call finished without manual action. This is a handful of observed cases, not a guarantee.
- Not built: a response cache and the NVIDIA/Groq fallback models (see Not done).

### M3.1 Skill Gap Analysis Agent
**Baseline (code, no LLM).** Set difference between the job's required and preferred skills and the student's skills (listed technical skills plus the technologies of their projects), after skill-name normalisation (`src/skill_gap/normalize.py`; the M2 evaluation script treated C, C++ and C# as the same key, the new normaliser keeps them apart, and the old script was left unchanged so the M2 numbers stay reproducible).

**LLM agent** (`src/skill_gap/agent.py`). The agent receives the baseline's missing skills as ground truth and returns, for each one, importance, priority, why it matters for this posting, 2 to 4 learning steps and a small project idea. The validator checks in code that exactly the missing skills are covered (no invented gaps, none skipped), importance is right, priorities are 1 to N and required skills come before preferred ones.

**More gap categories requested by the mentor** (`src/skill_gap/extras.py`, `src/skill_gap/qualification*.py`), kept in separate modules so the evaluated agent was not changed:
- *Partly demonstrated skills* (code): a required or preferred skill that is listed in the student's skills but is not in any project's technologies. This is our own definition.
- *Experience gap* (code): compares the posting's minimum years with the student's experience entries.
- *Education and qualification check* (LLM, validated): every requirement is copied from the posting; the LLM gives a verdict (`met`, `partly_shown`, `not_shown`) and must copy evidence from the profile. Code checks that each requirement is real text from the posting, none is missing, and the evidence is text from the profile. `not_shown` means the profile does not show it, not that the student lacks it.

**Evaluation protocol.** 15 cases fixed before any LLM output was seen: for each of the 5 M2 evaluation profiles, the jobs ranked 1, 5 and 10 in the saved M2 ranking (`data/eval/skill_gap_eval_set.json`). The metrics were written before the runs.

| Skill Gap agent (15 cases) | Result |
|---|---|
| Cases where the LLM was called | 14 (1 case had no gap) |
| First-attempt validation failures (before retry) | 0 of 14 |
| Valid after retries / average LLM calls | 14 of 14 / 1.00 |
| Missing skills found by the baseline | 50 (18 required, 32 preferred) |
| What the baseline gives for them | the list only |
| What the agent adds | 50 gaps, each with learning steps and a project idea (enforced by the schema, so this is a feature difference, not a quality result) |
| Project-reuse rule (at most 2 ideas per existing project) | broken in 1 case (P5, JOB-140: 6 ideas on one project); rough title-substring check |
| Ideas that mention no existing project title | 16 of 50 |

| Extra categories (15 cases) | Result |
|---|---|
| Partly demonstrated skills | 21 of 55 matched skills (counted per case, so a skill can repeat); at least one in 10 of 15 cases |
| Experience gap | never triggers: all 171 postings ask for "Fresher" (105) or "0-1 years" (66), and no evaluation profile has experience entries; the code was tested with fake postings |
| Education/qualification check | 44 requirement checks (15 education, 29 qualification); first-attempt failures 0 of 15; valid 15 of 15; 1.00 calls on average |
| Verdicts (a distribution, not accuracy) | education: met 10, partly shown 5, not shown 0; qualification: met 12, partly shown 9, not shown 8 |

**Quality of the advice: pending** (AI judge on a seeded sample of 10 cases and a manual check of 3; qualification verdicts: manual check of 5 requirements). The validator only guarantees that evidence is text from the profile, not that the verdict is right; one real example (B.Des student vs "B.Tech CS/IT or related", judged "partly shown") came with a note that the posting and profile do not support.

### M3.2 Resume and Cover Letter Customization Agent
The LLM writes only the summary, the order of the skills, 1 to 3 bullets per project, the order of the sections and the cover letter. **Education, experience and certifications are copied from the profile by code** (`src/resume/render.py`), so the LLM cannot change them.

The validator (`src/resume/validate.py`) rejects and sends back for retry: a skill or project that is not in the profile; a number that is not in the profile; a job skill the student does not have if it is named in the text; a bullet that names a technology of another project; keywords that are not real job skills the student has; a skills list that does not put job-matching skills first; a cover letter without the student's name or the company name, or outside 120 to 280 words, or naming a project that is not in the profile.

| Resume and cover letter (the top-ranked job of each of the 5 profiles) | Result |
|---|---|
| First-attempt validation failures | 0 of 5 |
| Valid after retries / average LLM calls | 5 of 5 / 1.00 |
| Job-matching skills among the first 3 skills | baseline (profile order) 2.40 of 3, tailored 3.00 of 3. The validator itself requires job-matching skills first, so this shows that the reordering works; it is not a quality result |
| Strength words ("strong", "extensive", "proficient", ...) in summary and letter | 17 in 5 cases (24 before a metric fix, see "Changes made after seeing results") |
| Cover letter length | 149 to 195 words |

**Limits.** The validator does not catch unsupported adjectives: a real output said "strong expertise in Power BI, Python and Tableau" although the profile does not state a skill level. In the Resume tab the generated text can be edited by hand, but there is no option to ask the AI to refine it. Quality rating by an AI judge on the 5 outputs: **pending**.

### M3.3 Interview Preparation Agent
For one student and one job the agent returns **11 questions**: 3 technical, 2 resume-based, 2 project-based, 2 role-specific and 2 HR, each with a difficulty and a preparation tip, plus 3 to 8 topics to revise and a short strategy. It uses the job's skills and responsibilities, the student's profile and the rule-based skill gap.

The validator (`src/interview/validate.py`) checks: the number of questions of each type; that every question is tied to something real (`based_on` must be copied from the job's skills or responsibilities, the student's project titles, or the student's resume items; HR questions use "general"); no duplicates; at least two difficulty levels; every missing required skill appears as a revision topic; and the topics include at least one job skill the student has and one project. It does **not** check the wording of the question or the tip.

| Interview Agent (15 cases, same as Skill Gap) | Result |
|---|---|
| First-attempt validation failures | 1 of 15 (9 revision topics when the limit is 8; fixed on the retry) |
| Valid after retries / average LLM calls | 15 of 15 / 1.07 |
| Questions generated | 165: easy 60, medium 92, hard 13 |
| Revision topics | 82 (5.5 per case): skill gap 44, job requirement 20, project 18 |
| Rough check: tips that may comment on missing profile detail (a rule in the prompt) | 6 of 165; substring match, so some hits may be false |
| Rough check: non-HR questions that name a job skill or a student project | agent 93 of 135 (69%); generic fixed question list (baseline) 0 of 165. The baseline cannot name them by design, so this is a feature difference, not a quality result |

**Quality rating: pending** (AI judge on 5 cases, manual check of 2). The optional **mock interview** (asking questions, scoring answers) was not built.

### M3.4 Conversational Career Assistant
**Router.** For each message one LLM call returns the tool and its arguments as JSON. Code checks that the tool exists, that job ids exist in the knowledge base, and that the arguments are sensible; if not, the problems are fed back (up to 3 attempts). References such as "the second one" or "it" are resolved from the session memory.

**Tools.** `search_internships`, `recommend_internships`, `explain_match`, `skill_gap`, `interview_prep`, `tailor_application`, `compare_jobs`, `job_details`. `recommend_internships`, `compare_jobs`, `job_details` and `search_internships` use retrieval and the rule-based coverage, so they make no LLM generation calls (search makes one embedding call); `recommend_internships` re-ranks only the few candidates returned by retrieval by required-skill coverage, so it is not the AI score of M2.

**Memory** (`src/assistant/session.py`): the student's profile, the selected job, the last list shown, and the recent conversation. **Agent loop** (`src/assistant/agent.py`): router, tool, router again with the tool result, until the router says no more tools are needed, with a limit of 3 steps per message and no repeated identical call. **Answer check:** the final answer is rejected and retried if it mentions a job id that is not in the tool results, the memory or the student's message (it does not check other facts or numbers). Errors in the LLM, the router or a tool produce a friendly message instead of a crash.

**Routing evaluation.** 20 test queries and the tool each should call were written and frozen before the router was run (`data/eval/routing_queries.json`): 8 with no memory, 5 after a list was shown, 7 with a selected job. Only the first routing step is tested (tools are not executed). The baseline is a keyword router with no LLM and no memory (`src/assistant/baseline_router.py`), written once and not tuned.

| Router | Correct tool | Correct tool and job ids | No memory / list shown / job selected |
|---|---|---|---|
| LLM router with memory | 20 of 20 | 20 of 20 | 8/8, 5/5, 7/7 |
| Keyword baseline | 16 of 20 | 11 of 20 | 5/8, 0/5, 6/7 |

The LLM router's first answer was valid in 20 of 20 queries (1.00 LLM calls per query). The baseline fails mainly where it needs memory ("the second one", "compare the first two"). **Caveats:** the queries are few, written by the developer, and their style is close to the reference rules in the router prompt, so 20 of 20 is an easy test and not proof of robustness.

**Manual multi-turn test (one run, one student).** Five messages in a row ("Which internships suit me?", "Why is the second one a good match for me?", "What am I missing for it?", "Give me interview questions for it", "Tailor my resume for it") chose the right tool each time; "the second one" and "it" were resolved to the same job, and the resume, cover letter and interview questions were shown unchanged. The run also showed two problems (every answer started with a greeting, and an internal field name leaked into one answer); both were fixed in the answer prompt and the tool notes and re-checked only with offline tests so far.

**What was not measured.** The mentor's list of evaluation points for the assistant is: response relevance, personalization, accuracy, consistency, quality of recommendations, context retention and helpfulness. Only routing accuracy and one manual multi-turn run (context retention) were done; the others are **not measured**. Response time per message was not measured either.

### Tests
Tests with a fake LLM (no API calls) are in `scripts/test_*.py` and passed on the author's machine: error classification (6 checks), retry loop (5), `score_job` error handling (3), skill-name normaliser (8), Skill Gap validator (9) and agent loop (5), qualification validator (14) and agent loop (5), Interview validator (16 and 3 edge cases) and agent loop (9), Resume validator (20 and 3) and agent loop with resume rendering (8 and 6), assistant tools and memory (29), router (15), assistant loop (14). The Skill Gap, qualification, Interview and Resume agents were each also run on one real case with the real LLM before their evaluation. These tests show that the logic is correct; they do not show how often a real LLM breaks the rules, which is what the evaluations above measure.

### Changes made after seeing results (for honesty)
- Skill Gap prompt: two rules were tightened after the first real call showed an invented job duty and forced project ideas (before the 15-case evaluation).
- Interview prompt and validator: revision topics were widened (job requirements and projects, not only skill gaps) and a rule against commenting on missing profile detail was added, after the first real call (before the 15-case evaluation). That rule is only in the prompt; 6 of 165 tips still matched the rough check.
- Resume evaluation: the word "deep" was removed from the strength-word list after the first run, because it matched "Deep Learning"; the count changed from 24 to 17. This was a bug in the metric, not in the agent.
- Assistant answer prompt: changed after the manual test (greeting and leaked note). The routing evaluation did not depend on it.
- No agent prompt was changed after its evaluation numbers were seen.

### Limitations
- Synthetic postings and profiles; all evaluations are small (5 profiles, 15 cases, 20 queries, 5 resume cases) and use one AI judge where a judge is used. Treat them as small experiments.
- Ground truth for skill gaps is the rule-based baseline, so "the agent covers exactly the baseline's gaps" is enforced by code and is not an accuracy result.
- The baseline's lenient name matching can wrongly treat a skill as matched: "PyTorch" matched "PyTorch Geometric" in one real case, so that gap was hidden. It was not corrected before the evaluations.
- Experience gaps never occur in this dataset; soft skills and certifications are empty in all evaluation profiles, so no gaps are reported for them. The postings have no separate soft-skill field.
- The validators check lists and ids, not wording: unsupported adjectives in the resume or letter, or an unsupported claim inside a question or tip, can pass.
- The assistant's answer check covers job ids only; other numbers or claims in the answer are not checked.
- Gemini free-tier limits (about 5 requests per minute) make each assistant message slow when several tools run; a message uses 2 to 4 LLM calls.

### Not done
- Mock interview with scoring of the student's answers (optional in the task).
- Refining the resume or cover letter on the student's request (the text can be edited by hand in the Resume tab, but the AI does not revise it).
- A multi-turn evaluation of the assistant with LLM-judged relevance, personalization and helpfulness; a LangGraph version for comparison.
- A response cache and the NVIDIA/Groq fallback models for `ask_llm()`.
- The FastAPI layer and the application tracking module from the architecture.

### Reproduce (Milestone 3)
```
python -m scripts.freeze_skill_gap_eval
python -m scripts.eval_skill_gap
python -m scripts.eval_qualification
python -m scripts.eval_interview
python -m scripts.eval_resume
python -m scripts.freeze_routing_queries
python -m scripts.eval_routing
python -m streamlit run app/main.py
```
The evaluation scripts save after every case and can be re-run to resume; they print metrics only when every case is complete. Offline tests: `python -m scripts.test_<name>`.

**Author:** Sunita Satpathy| Infosys Springboard Intern