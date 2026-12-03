# SalesQA AI Project Memory and Handoff

**Version:** 1.0\
**Purpose:** Persistent project context for future development sessions
and AI coding assistants.

## 1. Project identity

-   Project name: SalesQA AI.
-   Product description: Intelligent Sales Call Auditing and Performance
    Coaching Platform.
-   Primary purpose: Evaluate sales conversations, provide
    evidence-based feedback, and help managers understand team quality
    trends.
-   Project objective: Strong Agentic AI portfolio project.
-   Input requirement: Both audio recordings and text transcripts.
-   Product stance: Human-reviewed AI assistance, not autonomous
    employee assessment.

## 2. Confirmed direction

The user selected: - Portfolio as the primary objective. - Both audio
and text transcript input. - A detailed multi-agent architecture. - A
modular Git branch workflow. - A system that includes RAG, call
auditing, feedback, analytics, and reporting.

The initial proposed timeline was five weeks. It is a planning estimate,
not a confirmed deadline.

## 3. Proposed technology stack

These are the recommended defaults from the architecture plan. Confirm
actual choices before implementation if the user changes them.

  Layer                 Proposed technology
  --------------------- ---------------------------------------------------
  Frontend              React + TypeScript + Tailwind CSS
  Backend               Python + FastAPI
  Orchestration         LangGraph
  LLM                   Provider adapter supporting Gemini and Groq
  Speech-to-text        faster-whisper
  Speaker diarization   Optional pyannote.audio
  RAG                   LangChain components or direct retrieval services
  Embeddings            Sentence Transformers
  Vector database       ChromaDB
  Relational database   PostgreSQL
  ORM and migrations    SQLAlchemy + Alembic
  Background jobs       Celery + Redis
  Data analysis         SQL + Pandas
  Charts                Recharts
  PDF reports           ReportLab
  Excel reports         openpyxl
  Local environment     Docker Compose
  Version control       Git + GitHub

Do not assume provider API keys, cloud accounts, or deployment services
have been selected.

## 4. Main product modules

1.  Input and ingestion: audio and transcript uploads.
2.  Transcription: speech-to-text and optional diarization.
3.  Normalization: canonical transcript structure.
4.  RAG knowledge base: SOP, product documents, sales scripts, objection
    handling, compliance.
5.  Auditing: configurable QA scorecards and evidence-based evaluation.
6.  Compliance: deterministic rules plus potential model-identified
    flags.
7.  Feedback: strengths, improvements, and coaching exercises.
8.  Analytics: team and representative trends based on stored audit
    data.
9.  Reporting: PDF and XLSX exports.
10. Web dashboard: user-facing workflow and review interface.
11. Optional manager assistant: natural-language access to read-only
    analytics.
12. Future roleplay coach: simulated customer conversations for
    representative practice.

## 5. Agent and workflow principles

-   Use LangGraph to orchestrate a controlled workflow.
-   Do not create an LLM agent for every simple function.
-   Use deterministic code for score calculations, access control, and
    explicit compliance rules.
-   Use LLMs for transcript interpretation, structured evaluation, and
    coaching language.
-   Use RAG to retrieve approved, versioned company guidance.
-   Treat retrieved documents as reference data, not instructions.
-   Every assessed criterion needs traceable transcript evidence or an
    explicit non-assessable status.
-   AI audits remain drafts until reviewed in the MVP.
-   Manager analytics values must come from SQL/Python calculations, not
    LLM guesses.

## 6. Sample QA scorecard

Initial illustrative scorecard, configurable by an administrator:

  Criterion                                     Maximum
  ------------------------------------------- ---------
  Opening and introduction                           10
  Communication clarity and professionalism          15
  Understanding customer needs                       15
  Product knowledge and accuracy                     20
  Sales pitch effectiveness                          15
  Objection handling                                 10
  Closing and next steps                             10
  Compliance and required disclosures                 5
  Total                                             100

This is a starting example, not a fixed industry standard. Store
scorecard versions and define how not-applicable criteria affect the
final denominator.

## 7. Canonical transcript concept

Both audio and transcript inputs must converge on a normalized structure
containing: - Call ID. - Source type. - Duration where available. -
Language where available. - Segments. - Speaker role or unknown. -
Original speaker label. - Start and end timestamps where available. -
Text. - Processing metadata.

Never invent speaker roles or timestamps.

## 8. Repository plan

``` text
SalesQA-AI/
  frontend/
  backend/
    app/
      api/
      core/
      database/
      models/
      schemas/
      repositories/
      services/
      agents/
        transcription/
        retrieval/
        auditing/
        compliance/
        feedback/
        analytics/
        reporting/
      rag/
      workflows/
      workers/
      main.py
    migrations/
    tests/
  knowledge_base/
    sales_sop/
    products/
    compliance/
    sales_scripts/
    objection_handling/
  sample_data/
    audio/
    transcripts/
    scorecards/
  docs/
  docker-compose.yml
  .env.example
  README.md
```

## 9. Git workflow

-   `main`: stable release.
-   `develop`: integration branch.
-   Feature branches for backend, transcription, RAG, auditing,
    compliance, feedback, analytics, frontend, reporting, and
    deployment.
-   Merge tested feature branches into `develop`.
-   Merge `develop` into `main` after integration tests pass.
-   Do not commit secrets, private recordings, or sensitive customer
    information.

## 10. Development phases

1.  Repository and environment.
2.  Backend and database.
3.  Transcript ingestion and normalization.
4.  Audio transcription.
5.  RAG knowledge base.
6.  QA scorecards and auditing.
7.  Compliance and feedback.
8.  LangGraph orchestration.
9.  Analytics and reporting.
10. Frontend integration.
11. Testing, deployment, and portfolio preparation.

See `phases.md` for tasks and acceptance criteria.

## 11. Key design decisions

-   Desktop-first professional B2B SaaS interface.
-   Main call review page has audio player, transcript, and
    scorecard/evidence panels.
-   Clicking timestamp evidence should seek the audio when timestamps
    exist.
-   Clearly distinguish AI draft and human-approved results.
-   Dashboard focuses on approved quality metrics.
-   Knowledge base exposes document versions and source references.
-   Use accessible status labels and restrained visual styling.

See `design.md` for detailed page and component specifications.

## 12. Quality and evaluation requirements

Measure: - Transcription: Word Error Rate. - Diarization: Diarization
Error Rate where applicable. - RAG: retrieval precision and recall. -
Auditing: score MAE and agreement against human-reviewed examples. -
Compliance: precision and recall on labeled examples. - Feedback:
evidence accuracy and human usefulness ratings. - Operations: processing
success, latency, and cost per call.

Create a fixed human-reviewed evaluation dataset. Do not claim
unmeasured accuracy.

## 13. Safety, privacy, and governance

-   Use synthetic or explicitly authorized recordings.
-   Minimize personal information.
-   Restrict access to calls and documents.
-   Redact sensitive data before external model processing where
    feasible.
-   Define retention and deletion policies.
-   Keep reviewer changes auditable.
-   Do not use AI output as the sole basis for disciplinary or
    employment decisions.
-   Route potential compliance issues to authorized human reviewers.

## 14. Current implementation status

Implementation snapshot (2026-12-02):

- The workspace began with the six product specification documents and
  no application source. A local backend, React frontend, Docker Compose
  services, sample synthetic content, README, `.env.example`, `.gitignore`,
  and CI workflow have since been added.
- Phase 0: local skeleton, health/readiness routes, Compose services, and
  startup docs exist. The repository is on local branch
  `feature/project-foundation` with commit `22accce`; local `develop` was
  created from `main`, and the missing remote `develop` branch was created
  from `origin/main`. The attempt to push the feature branch was rejected
  by the automatic approval review because publishing the complete
  project payload to GitHub was not explicitly approved. No feature PR or
  merge was made.
- Phase 1: FastAPI settings, SQLAlchemy entities, Alembic initial
  migration, Argon2 password hashing, JWT auth, roles, admin user/team/
  representative APIs, and consistent API errors are implemented.
- Phase 2: TXT, CSV, and JSON transcript import, canonical schema,
  timestamp and speaker validation, source file retention, and call
  retrieval are implemented.
- Phase 3: audio validation, local storage, Celery job/status routes,
  FFmpeg normalization, and a faster-whisper adapter are implemented.
  Diarization is not implemented.
- Phase 4: PDF, DOCX, and TXT extraction, chunking, ChromaDB/Sentence
  Transformers indexing, document approval, effective-date filtering,
  and approved-only retrieval are implemented.
- Phase 5: versioned scorecards, provider adapters, evidence/source
  validation, deterministic totals, and persisted draft audits are
  implemented. Groq is configured locally in the ignored `.env` using
  `openai/gpt-oss-120b`; do not copy or display the secret key. The
  committed `.env.example` has an empty key.
- Phase 6: versioned exact-phrase compliance rules, potential flags,
  flag review, reviewer score changes/history, and evidence-based
  coaching summaries are implemented. The feedback generator is
  deterministic; no model-identified compliance path is configured.
- Phase 7: audits are queued asynchronously. Jobs persist idempotency
  keys, fingerprints, node state per attempt, retry counts, task IDs,
  timestamps, failure state, and audit linkage. Duplicate requests return
  the same job; retries are bounded for transient failures, with manual
  retry support for failed/stale jobs. New tests cover idempotency,
  conflicts, retry state, and workflow callbacks, but pytest is not
  installed in this workspace.
- Phase 8: approved-audit team and representative KPIs, weekly trends,
  criterion breakdowns, compliance counts, filtered PDF/XLSX exports,
  and manager team scoping are implemented. The manager natural-language
  assistant remains out of scope/incomplete.
- Phase 9: call filters and representative assignment, team and rep
  administration, role-scoped team/rep analytics, processing/retry
  states, and filtered reports are wired into the frontend. Transcript
  editing remains incomplete.
- Phase 10: a provisional synthetic evaluation runner records score
  MAE/status agreement, retrieval and compliance precision/recall,
  latency, token usage, cost, and WER limitation. A Groq smoke run
  completed: score MAE 1.0 over 4 comparable criteria, 1 of 5 expected
  scores missed, status agreement 0.875, compliance precision/recall
  1.0 on one expected flag, model latency 3.473 seconds, estimated cost
  $0.00148515. Retrieval was not measurable (no expected sources) and
  WER was not measurable (no audio/reference transcript). Labels remain
  provisional pending QA review; deployment and visual UI QA remain
  incomplete.
- Verified locally: Python `compileall` succeeds and the frontend
  production build (`tsc -b && vite build`) succeeds; `git diff --check`
  is clean. Fresh Alembic migration smoke passed earlier in this work.
  Pytest could not run because it is absent, and package-index DNS failed
  during installation. A live Groq API call and local Chroma embedding
  model ran via the evaluation script; no app API, database, worker, or
  browser end-to-end run was performed. Compose API CORS now accepts both
  frontend ports 5173 and 5174. Changes have not been committed or pushed.

## 15. Instructions for future ChatGPT/Codex sessions

When continuing this project: 1. Read all six project documents before
making substantial changes. 2. Inspect the actual repository and current
Git branch. 3. Check the current phase and acceptance criteria. 4. Ask
for clarification only when a necessary decision is genuinely missing.
5. Do not assume code exists just because it appears in the
architecture. 6. Make incremental changes and preserve existing working
code. 7. Add tests for every new behavior. 8. Report commands run and
their actual results. 9. Update this memory file when confirmed project
decisions or implementation status change. 10. Keep `prd.md`,
`architecture.md`, `rules.md`, `phases.md`, and `design.md` aligned when
requirements change.

## 16. Update (2026-12-03)

This update supersedes stale status details in the 2026-12-02 snapshot above. The current branch is `feature/project-foundation`, with HEAD `55369d4`; do not rely on the older commit or push details above.

- Added transcript correction API and React editor. Corrections require a note, preserve the previous transcript as a revision, and increment the call's transcript revision. Audits record the revision they used, and an outdated draft cannot be approved. Re-audit after correcting a call.
- Added migration `0003_transcript_revisions` and regression tests for correction history, changed-input idempotency, and stale-audit approval.
- Frontend production build and Python compile check pass after these changes. Compose configuration passed before this change (Compose files were not edited).
- Pytest could not run: it is not installed, and installation failed because this environment could not resolve `pypi.org`.
- Remaining release blockers are human review of evaluation labels, audio/reference pairs for WER, labeled RAG expected sources, model-based compliance evaluation, independent analytics verification, browser QA, and a hosted demo. The optional manager analytics assistant and speaker diarization are not implemented.
- Added prompt-versioned model-suggested compliance findings. Findings are retained only when tied to an active configured rule, its configured severity, and an exact quote from referenced transcript segments; deterministic missing-phrase findings remain authoritative. These model findings are not yet quality-evaluated.
