# SalesQA AI Development Phases

**Version:** 1.0\
**Planning horizon:** 5-week MVP, with optional extension\
**Method:** Feature branches merged into `develop`, then stable releases
to `main`.

## 1. Delivery strategy

Build a reliable end-to-end call audit before adding advanced autonomy.
The first milestone is a user uploading a transcript, receiving a
structured, evidence-based audit, reviewing it, and seeing the approved
result in analytics. Audio transcription is added as a second input path
into the same workflow.

## 2. Phase overview

  Phase   Focus                           Estimate Main outcome
  ------- ----------------------------- ---------- --------------------------
  0       Repository and environment         1 day Working project skeleton
  1       Backend and data foundation     2-3 days API and database
  2       Transcript ingestion            2-3 days Canonical transcript
  3       Audio transcription             2-3 days Audio-to-transcript
  4       RAG knowledge base              2-3 days Grounded retrieval
  5       QA auditing                     3-4 days Evidence-based scores
  6       Compliance and feedback         2-3 days Flags and coaching
  7       LangGraph workflow                2 days Orchestrated pipeline
  8       Analytics and reporting         2-3 days Manager insights
  9       Frontend integration            4-5 days Usable web application
  10      Testing and deployment          3-4 days Portfolio demo

Estimates are approximate and assume focused MVP scope. Some tasks can
run in parallel after API contracts are agreed.

## 3. Phase 0: Repository and environment

### Tasks

-   Create GitHub repository.
-   Create `main` and `develop`.
-   Add project documentation.
-   Add `.gitignore` and `.env.example`.
-   Create backend and frontend skeletons.
-   Configure Docker Compose for PostgreSQL and ChromaDB.
-   Add basic CI workflow if time permits.

### Acceptance criteria

-   Project starts locally using documented commands.
-   Secrets and local data are ignored by Git.
-   Backend health endpoint works.
-   Database connection works.

### Branch

`feature/project-foundation`

## 4. Phase 1: Backend and database foundation

### Tasks

-   Set up FastAPI application.
-   Configure settings and logging.
-   Configure PostgreSQL and SQLAlchemy.
-   Add Alembic migrations.
-   Create user, team, representative, call, scorecard, and
    processing-job models.
-   Add authentication and role-based authorization.
-   Add consistent API error schemas.

### Acceptance criteria

-   Database migrations run successfully.
-   Protected endpoints reject unauthenticated users.
-   Role permissions are tested.
-   API documentation is available through OpenAPI.

### Branch

`feature/backend-foundation`

## 5. Phase 2: Transcript ingestion and normalization

### Tasks

-   Define canonical transcript Pydantic schema.
-   Support TXT, CSV, and JSON imports.
-   Validate speaker roles and timestamps.
-   Store source and normalized transcript separately.
-   Create call detail and transcript retrieval endpoints.
-   Add test fixtures.

### Acceptance criteria

-   Valid transcript files import successfully.
-   Invalid or ambiguous files return useful errors.
-   Missing timestamps remain missing rather than being fabricated.
-   Different supported formats normalize to the same schema.

### Branch

`feature/transcript-ingestion`

## 6. Phase 3: Audio transcription

### Tasks

-   Add audio upload validation.
-   Configure local file storage for development.
-   Integrate faster-whisper.
-   Add FFmpeg audio normalization.
-   Add optional speaker diarization.
-   Create background processing jobs.
-   Expose job status and failure reasons.
-   Map speaker labels to roles through metadata or reviewer correction.

### Acceptance criteria

-   Supported audio uploads create a processing job.
-   Worker creates transcript segments with timestamps where available.
-   Transcription failures are visible and retryable when appropriate.
-   Audio output enters the same canonical transcript pipeline as text
    imports.

### Branch

`feature/audio-transcription`

## 7. Phase 4: RAG knowledge base

### Tasks

-   Support PDF, DOCX, and TXT documents.
-   Extract and clean text.
-   Implement section-aware chunking.
-   Attach document category, version, status, and page/section
    metadata.
-   Generate embeddings.
-   Store chunks in ChromaDB.
-   Implement filtered retrieval.
-   Display source references.
-   Create a small set of synthetic sales SOP and product documents.

### Acceptance criteria

-   Documents can be uploaded and indexed.
-   Retrieval returns relevant passages and metadata.
-   Unapproved documents are excluded from operational retrieval.
-   A query with no useful result returns an explicit no-evidence
    response.
-   Retrieval tests use known questions and expected sources.

### Branch

`feature/rag-knowledge-base`

## 8. Phase 5: QA scorecards and auditing agent

### Tasks

-   Implement configurable scorecard criteria.
-   Implement scorecard versioning.
-   Define statuses: assessed, insufficient evidence, not applicable.
-   Create structured audit output schema.
-   Build auditing prompt and provider adapter.
-   Retrieve relevant context for audit criteria.
-   Validate score ranges and evidence references.
-   Calculate final scores in deterministic code.
-   Persist draft audits.

### Acceptance criteria

-   Audit output conforms to schema.
-   Scores never exceed criterion maxima.
-   Each assessed criterion has traceable evidence.
-   Unassessable criteria are not silently awarded full marks.
-   Scorecard version is saved with every audit.
-   A fixed test set can be evaluated repeatedly.

### Branch

`feature/auditing-agent`

## 9. Phase 6: Compliance and feedback

### Tasks

-   Define configurable compliance rules.
-   Add deterministic checks for explicit rules.
-   Allow the model to identify potential concerns.
-   Store evidence, severity, and review status.
-   Build feedback generation from audit findings.
-   Generate actionable coaching exercises.
-   Add human review and correction endpoints.

### Acceptance criteria

-   Compliance flags are labeled as potential findings.
-   Each flag includes a rule or transcript evidence reference.
-   Reviewers can approve, dismiss, or amend findings.
-   Feedback is tied to observed call behavior.
-   Reviewer decisions are recorded.

### Branches

`feature/compliance-checks`\
`feature/feedback-agent`

## 10. Phase 7: LangGraph orchestration

### Tasks

-   Define shared graph state.
-   Implement nodes for normalization, retrieval, audit, validation,
    compliance, and feedback.
-   Add conditional paths for failures and human review.
-   Add bounded retries.
-   Persist job and node status.
-   Add workflow integration tests.

### Acceptance criteria

-   Transcript and audio paths converge on the same audit workflow.
-   Failures produce clear states.
-   Re-running a job does not create duplicate audit records
    unexpectedly.
-   Workflow outputs match the documented schemas.

### Branch

`feature/langgraph-workflow`

## 11. Phase 8: Analytics and reporting

### Tasks

-   Define metric formulas and filters.
-   Build SQL queries for team and representative metrics.
-   Separate draft and approved audit metrics.
-   Add date-range and team filters.
-   Generate PDF and XLSX exports.
-   Add a read-only manager analytics assistant if time permits.

### Acceptance criteria

-   Dashboard metrics match independently verified SQL results.
-   Reports show date range, filters, scorecard version, and audit
    status.
-   Manager assistant cannot execute arbitrary SQL or access
    unauthorized teams.
-   Numerical answers are generated from query results.

### Branch

`feature/analytics-reporting`

## 12. Phase 9: Frontend integration

### Tasks

-   Build login and role-aware navigation.
-   Build dashboard.
-   Build upload page.
-   Build call list and filters.
-   Build call review screen with audio player, transcript, evidence,
    and scores.
-   Build knowledge base management page.
-   Build representative and team analytics.
-   Connect API loading, error, and job status states.
-   Add responsive layout and accessible controls.

### Acceptance criteria

-   Main user journeys work from the browser.
-   Users see processing status and useful errors.
-   Reviewers can inspect evidence and submit decisions.
-   Role restrictions are reflected in the UI and enforced by the API.
-   Charts use backend-provided metrics.

### Branch

`feature/frontend`

## 13. Phase 10: Testing, deployment, and portfolio preparation

### Tasks

-   Create human-reviewed sample calls.
-   Measure transcription WER.
-   Measure audit score MAE and agreement.
-   Evaluate RAG retrieval precision/recall.
-   Evaluate compliance precision/recall.
-   Test authorization and upload validation.
-   Add structured logs and cost/latency tracking.
-   Dockerize application.
-   Deploy a demo using synthetic data.
-   Prepare README, architecture diagram, screenshots, and demo video.

### Acceptance criteria

-   Core tests pass.
-   Evaluation results and limitations are documented.
-   No private recordings or secrets are in the public repository.
-   A new developer can run the project using README instructions.
-   Demo data is synthetic or explicitly authorized.

### Branch

`feature/testing-deployment`

## 14. Suggested weekly schedule

### Week 1

-   Phase 0 and 1.
-   Transcript schema and import start.
-   Deliver a running backend with database and transcript upload.

### Week 2

-   Finish transcript ingestion.
-   Implement audio transcription.
-   Begin RAG.
-   Deliver a normalized transcript from both input types.

### Week 3

-   Finish RAG.
-   Implement scorecards and auditing.
-   Add compliance and feedback.
-   Deliver a structured draft audit.

### Week 4

-   Integrate LangGraph.
-   Build analytics and reporting.
-   Develop the frontend.
-   Deliver an end-to-end review flow.

### Week 5

-   Complete frontend.
-   Test and evaluate.
-   Deploy demo.
-   Finish documentation and presentation.

## 15. Optional advanced phase

After MVP acceptance: - AI sales roleplay coach. - Representative
coaching plans. - Manager natural-language analytics assistant. -
Multilingual transcription and evaluation. - CRM integration. - Live
call analysis, subject to consent, legal review, and technical
constraints.

## 16. Release gates

### Gate A: Data foundation

Audio and transcript inputs normalize correctly.

### Gate B: Trustworthy audit

Scores have evidence, scorecard versions, and human review.

### Gate C: Grounded evaluation

RAG sources are traceable and retrieval is tested.

### Gate D: Business value

Managers can identify trends from approved data.

### Gate E: Portfolio readiness

Application is reproducible, documented, evaluated, and demonstrable.

## 17. Implementation status (2026-12-03)

This status reflects code present in the repository and checks actually
run. “Implemented” does not mean every acceptance criterion has passed.

  Phase   Status                         Remaining acceptance work
  ------- ------------------------------ -----------------------------------
  0       Implemented                    Run the complete documented stack
  1       Implemented                    Run API and role integration tests
  2       Implemented                    Run import and correction API tests
  3       Implemented with limitation    Verify audio flow; diarization is
                                          optional and unavailable
  4       Implemented                    Add labeled expected-source queries
                                          and measure retrieval quality
  5       Implemented, provisional        QA-review benchmark labels and
                                          measure on a representative set
  6       Implemented, not evaluated     Measure model-identified flag
                                          precision/recall on human labels
  7       Implemented                    Run workflow/retry/idempotency tests
  8       Implemented, assistant omitted Independently verify SQL metrics;
                                          manager assistant is optional
  9       Implemented, browser QA pending Exercise role-based journeys in UI
  10      Not release-ready               Human-reviewed dataset, WER data,
                                          full test run, and hosted demo remain

### Verification performed in this workspace

- `python -m compileall -q backend/app backend/migrations backend/tests`:
  passed after the transcript correction changes.
- `npm run build` from `frontend`: passed after the transcript review UI
  changes.
- `docker compose config --quiet`: passed before the transcript changes;
  the Compose file itself was not changed.
- `python -m pytest backend/tests`: not run; pytest is absent and package
  installation failed because this environment could not resolve pypi.org.
- Browser, live API/database/worker integration, and hosted deployment:
  not verified in this session.

Release gates A and B are implemented but require end-to-end verification;
Gate C lacks a labeled retrieval set; Gate D lacks independent SQL
verification; Gate E is not passed until tests, documentation, and a
reproducible demo are verified.
