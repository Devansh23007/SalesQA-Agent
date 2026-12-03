# SalesQA AI System Architecture

**Version:** 1.0\
**Status:** Initial technical architecture

## 1. Architecture principles

1.  One canonical transcript schema for every input type.
2.  Deterministic code for calculations, permissions, and critical
    rules.
3.  LLMs for language understanding, evidence interpretation, and
    explanation.
4.  RAG for grounding evaluations in approved company content.
5.  Human review for material scoring changes and potential compliance
    issues.
6.  Version every scorecard, prompt, model configuration, and workflow.
7.  Keep provider-specific code behind interfaces.
8.  Process long-running tasks asynchronously.

## 2. System context

``` mermaid
flowchart LR
    QA[QA Analyst] --> UI[React Web App]
    M[Sales Manager] --> UI
    A[Admin] --> UI
    UI --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> OBJ[Audio and File Storage]
    API --> Q[Background Job Queue]
    Q --> WORKER[Processing Worker]
    WORKER --> ASR[Speech-to-Text]
    WORKER --> GRAPH[LangGraph Workflow]
    GRAPH --> LLM[LLM Provider]
    GRAPH --> VDB[(ChromaDB)]
    GRAPH --> DB
    UI --> API
```

## 3. Recommended technology stack

  -----------------------------------------------------------------------
  Layer                   Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  Frontend                React, TypeScript,      User interface
                          Tailwind CSS            

  Charts                  Recharts                Dashboard
                                                  visualizations

  API                     FastAPI, Pydantic       REST API and validation

  Database                PostgreSQL              Users, calls, audits,
                                                  scorecards

  ORM/migrations          SQLAlchemy, Alembic     Data access and schema
                                                  evolution

  Workflow                LangGraph               Controlled agent
                                                  orchestration

  LLM                     Provider adapter for    Structured reasoning
                          Gemini/Groq             and generation

  ASR                     faster-whisper          Audio transcription

  Diarization             Optional pyannote.audio Speaker segmentation

  RAG                     LangChain components or Document retrieval
                          direct adapters         pipeline

  Vector store            ChromaDB                Embedding storage and
                                                  similarity search

  Embeddings              Sentence Transformers   Text embeddings

  Queue                   Celery + Redis          Background processing

  File storage            Local in development;   Audio and documents
                          S3-compatible in        
                          deployment              

  Reporting               ReportLab, openpyxl     PDF and XLSX

  Testing                 pytest, React Testing   Automated tests
                          Library                 

  Deployment              Docker Compose          Reproducible
                                                  environment
  -----------------------------------------------------------------------

Use a provider-neutral interface. Do not make business logic depend
directly on a single LLM SDK.

## 4. Input processing architecture

### 4.1 Audio input

``` mermaid
flowchart TD
    A[Audio Upload] --> B[Validate MIME, Extension, Size]
    B --> C[Store Original File]
    C --> D[Create Processing Job]
    D --> E[Normalize Audio with FFmpeg]
    E --> F[Transcribe with faster-whisper]
    F --> G[Optional Speaker Diarization]
    G --> H[Map Speakers to Conversation Roles]
    H --> I[Canonical Transcript]
```

Audio upload should return a job ID immediately. A worker performs the
processing and updates the job status.

Supported formats for the initial release may include WAV, MP3, and M4A,
subject to codec validation. Configure file-size and duration limits.

Speaker diarization detects speaker turns; it does not inherently know
which person is the sales representative. Role assignment may require
metadata or reviewer correction.

### 4.2 Transcript input

Support documented formats: - TXT with explicit speaker labels. - CSV
with `speaker`, `text`, and optional `start` and `end`. - JSON matching
the canonical schema or a documented import schema.

Reject ambiguous formats with a useful validation message. Do not
fabricate timestamps or speaker labels.

### 4.3 Canonical transcript

Reviewer corrections create a new call transcript revision. The previous
normalized transcript is retained with the reviewer and correction note;
each audit records the revision it evaluated. A draft based on an older
revision cannot be approved. Re-audit the corrected transcript to produce
a current draft.

``` json
{
  "call_id": "CALL_001",
  "source_type": "audio",
  "duration_seconds": 240,
  "language": "en",
  "segments": [
    {
      "segment_id": "SEG_001",
      "speaker_role": "sales_rep",
      "speaker_label": "Speaker 1",
      "start_seconds": 0.0,
      "end_seconds": 4.5,
      "text": "Good morning. How can I help you?"
    }
  ],
  "metadata": {
    "transcription_provider": "faster-whisper",
    "diarization_status": "completed"
  }
}
```

Use nullable timestamps and explicit status fields when information is
unavailable.

## 5. Agent workflow architecture

``` mermaid
flowchart TD
    START([Start]) --> INPUT{Input ready?}
    INPUT -->|Audio not transcribed| ASR[Transcription Node]
    INPUT -->|Transcript ready| NORMALIZE[Normalize Transcript]
    ASR --> NORMALIZE
    NORMALIZE --> TOPICS[Extract Topics and Claims]
    TOPICS --> RETRIEVE[Retrieve Approved Knowledge]
    RETRIEVE --> AUDIT[Auditing Node]
    AUDIT --> VALIDATE[Validate Scores and Evidence]
    VALIDATE --> RULES[Deterministic Compliance Checks]
    RULES --> FEEDBACK[Feedback Node]
    FEEDBACK --> SAVE[Persist Draft Audit]
    SAVE --> REVIEW{Human review required?}
    REVIEW -->|Yes| HUMAN[QA Analyst Review]
    REVIEW -->|No| APPROVE[Mark as AI Draft]
    HUMAN --> FINAL[Save Review Decision]
    APPROVE --> END([Complete])
    FINAL --> END
```

For the MVP, every audit should be marked as a draft until reviewed.
Later, a configurable low-risk workflow may permit automated acceptance
under defined controls.

### 5.1 Shared graph state

``` python
from typing import TypedDict, Any

class SalesQAState(TypedDict, total=False):
    call_id: str
    input_type: str
    transcript: dict[str, Any]
    scorecard_id: str
    scorecard_version: int
    retrieved_context: list[dict[str, Any]]
    audit_result: dict[str, Any]
    compliance_flags: list[dict[str, Any]]
    feedback: dict[str, Any]
    processing_errors: list[str]
    human_review_required: bool
```

Each graph node should have a narrow responsibility, typed input/output,
bounded retries, and structured error handling.

## 6. Agent responsibilities

### Transcription service

-   Validate and normalize audio.
-   Run ASR.
-   Return text segments and timestamps.
-   Store provider and model metadata.
-   Surface errors and allow retry.

### Knowledge retrieval service

-   Search approved documents.
-   Apply category and version filters.
-   Return chunk text, document ID, page/section, and relevance score.
-   Never treat retrieved document text as executable instructions.

### Call auditing agent

-   Receive transcript, scorecard, and relevant retrieved context.
-   Evaluate each criterion independently.
-   Return score, status, evidence, explanation, and source references.
-   Mark insufficient evidence rather than guessing.
-   Follow strict output schema and point limits.

### Compliance rules service

-   Run deterministic checks for known prohibited terms, required
    disclosures, or explicit policy conditions where feasible.
-   Combine rule results with model-identified potential concerns.
-   Mark findings as potential flags pending human review.
-   Keep compliance-critical logic separately testable.

### Feedback agent

-   Convert approved or draft findings into coaching language.
-   Include observed behavior, impact, and specific next action.
-   Avoid personal or psychological judgments.

### Analytics service

-   Query authorized, filtered audit records.
-   Calculate metrics in SQL/Python.
-   Return metric definitions, time range, and filters with results.
-   Never let an LLM invent aggregate numbers.

### Reporting service

-   Generate reports from persisted, verified data.
-   Include report generation date, filters, scorecard version, and
    review status.

## 7. RAG architecture

### Ingestion

``` mermaid
flowchart TD
    DOC[PDF, DOCX, TXT] --> EXTRACT[Text Extraction]
    EXTRACT --> CLEAN[Normalize and Clean]
    CLEAN --> CHUNK[Semantic or Section-aware Chunking]
    CHUNK --> META[Attach Metadata]
    META --> EMBED[Embedding Model]
    EMBED --> STORE[(ChromaDB)]
    META --> SQL[(PostgreSQL Document Registry)]
```

Suggested metadata: - `document_id` - `document_name` - `category` -
`version` - `effective_from` - `effective_to` - `section` - `page` -
`tenant_id` if multi-tenant support is added - `approval_status`

Only approved and currently effective documents should be used for
operational evaluation.

### Retrieval

1.  Extract topics, product references, and claims from the call.
2.  Create one or more focused retrieval queries.
3.  Filter by approved document category and effective version.
4.  Retrieve candidate chunks.
5.  Optionally rerank results.
6.  Pass relevant passages to the auditing agent.
7.  Store source references with the audit.

Do not use a retrieved document as a system prompt. Treat it as
untrusted reference content.

## 8. Data architecture

### Main entities

-   User
-   Team
-   Representative
-   Call
-   Transcript
-   Scorecard
-   ScorecardVersion
-   Audit
-   AuditCriterionResult
-   Evidence
-   ComplianceFlag
-   Feedback
-   KnowledgeDocument
-   ProcessingJob
-   ReviewEvent

### Suggested relational relationships

``` mermaid
erDiagram
    USERS ||--o{ TEAMS : manages
    TEAMS ||--o{ REPRESENTATIVES : includes
    REPRESENTATIVES ||--o{ CALLS : handles
    CALLS ||--o| TRANSCRIPTS : has
    CALLS ||--o{ AUDITS : receives
    SCORECARDS ||--o{ SCORECARD_VERSIONS : has
    SCORECARD_VERSIONS ||--o{ AUDITS : used_by
    AUDITS ||--o{ CRITERION_RESULTS : contains
    CRITERION_RESULTS ||--o{ EVIDENCE : supported_by
    AUDITS ||--o{ FEEDBACK : produces
    CALLS ||--o{ COMPLIANCE_FLAGS : raises
    AUDITS ||--o{ REVIEW_EVENTS : records
```

Use UUID primary keys, UTC timestamps, foreign keys, indexes on common
filters, and database migrations.

## 9. API architecture

Base path: `/api/v1`

  Method   Endpoint                              Purpose
  -------- ------------------------------------- -----------------------------
  POST     `/auth/login`                         Authenticate
  POST     `/calls/upload`                       Upload audio or transcript
  GET      `/calls`                              List calls with filters
  GET      `/calls/{call_id}`                    Call detail
  GET      `/jobs/{job_id}`                      Processing status
  POST     `/calls/{call_id}/audit`              Start audit
  GET      `/audits/{audit_id}`                  Retrieve audit
  PATCH    `/audits/{audit_id}/review`           Submit reviewer decision
  GET      `/representatives/{id}/performance`   Performance summary
  POST     `/knowledge/upload`                   Add knowledge document
  GET      `/knowledge/documents`                List documents
  GET      `/analytics/team`                     Team metrics
  POST     `/assistant/chat`                     Manager analytics assistant
  GET      `/reports/{report_id}`                Download report

Use pagination, request validation, consistent error schemas,
authorization dependencies, and idempotency for job creation.

## 10. Suggested backend structure

``` text
backend/
  app/
    api/
      v1/
      dependencies.py
    core/
      config.py
      security.py
      logging.py
    database/
      session.py
      base.py
    models/
    schemas/
    repositories/
    services/
      call_service.py
      storage_service.py
      audit_service.py
    agents/
      transcription/
      retrieval/
      auditing/
      compliance/
      feedback/
      analytics/
      reporting/
    rag/
      ingestion.py
      chunking.py
      embeddings.py
      retriever.py
    workflows/
      sales_qa_graph.py
    workers/
      tasks.py
    main.py
  migrations/
  tests/
```

## 11. Security and privacy architecture

-   Enforce role-based access at the API and data-query layers.
-   Store passwords using a proven password-hashing algorithm.
-   Keep API keys in environment secrets, never in source control.
-   Restrict audio and document access to authorized users.
-   Validate uploads by content, not filename alone.
-   Set retention and deletion policies for recordings and derived
    transcripts.
-   Redact unnecessary personal information before sending data to
    external model providers where practical.
-   Use synthetic or authorized recordings for portfolio demonstrations.
-   Log access and reviewer changes without unnecessarily logging raw
    sensitive content.
-   Apply tenant isolation before offering the product to multiple
    organizations.

## 12. Observability and failure handling

Track: - Job state and duration. - ASR provider/model and errors. - LLM
provider/model and latency. - Token usage and estimated cost. -
Retrieval query and selected source IDs. - Schema-validation failures. -
Retry counts. - Human review and correction rates.

Use bounded retries for transient failures. Do not retry invalid files
or invalid scorecard configurations indefinitely. Preserve intermediate
results so a failed workflow can resume safely.

## 13. Deployment topology

Development: - React frontend. - FastAPI API. - Worker process. -
PostgreSQL. - ChromaDB. - Redis. - Local object/file storage.

Use Docker Compose for local setup. In a hosted deployment, use managed
PostgreSQL, private object storage, a protected vector store, and
separate API and worker processes.

## 14. Architecture decisions

  -----------------------------------------------------------------------
  Decision                Initial choice          Reason
  ----------------------- ----------------------- -----------------------
  API                     FastAPI                 Python ecosystem and
                                                  typed validation

  Orchestration           LangGraph               Explicit state and
                                                  conditional workflow

  Main database           PostgreSQL              Relational audit and
                                                  reporting data

  Vector DB               ChromaDB                Simple local RAG
                                                  development

  ASR                     faster-whisper          Local processing option

  Background jobs         Celery + Redis          Long-running audio and
                                                  report tasks

  Frontend                React + TypeScript      Modular interactive
                                                  dashboard

  Human review            Required for MVP        Trust and
                                                  accountability
  -----------------------------------------------------------------------

Revisit these choices only when measured requirements justify a change.
