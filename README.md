# SalesQA AI

SalesQA AI helps a quality assurance (QA) team review sales calls consistently. It turns a call recording or transcript into an **evidence-linked audit draft**: the draft shows how the call compares with a scorecard, points to supporting transcript quotes, flags possible compliance issues, and suggests coaching feedback.

The system is designed to support human reviewers, not replace them. An AI-generated result is a draft. A QA analyst checks the evidence, confirms or dismisses possible findings, and approves the final score. Only approved audits are used in team analytics.

> This repository is an MVP and includes synthetic demo data. See [Current scope and limitations](#current-scope-and-limitations) before interpreting results as production or model-accuracy claims.

## What you can do

- Upload a call recording or import a transcript.
- Review the transcript and correct it when needed.
- Compare a call with a configurable scorecard and your team's approved guidance, such as sales playbooks, product information, and compliance rules.
- Inspect the evidence behind each criterion and review possible compliance findings.
- Approve or reject the audit draft, then use approved audits in analytics.
- Manage users with administrator, QA analyst, and sales manager roles.

## How it works

1. **Add a call.** Upload an audio file (`.wav`, `.mp3`, or `.m4a`) for transcription, or import a transcript (`.txt`, `.csv`, or `.json`). Both routes are converted into a common transcript format with speaker and timestamp fields where available.
2. **Prepare the review.** The transcript can be checked and edited. Editing creates a new transcript revision so an audit based on an older version cannot accidentally be approved.
3. **Gather relevant guidance.** The system searches the knowledge base for approved, in-date company material related to the call and scorecard. This gives the audit context such as product facts, sales practices, and compliance requirements.
4. **Create an audit draft.** The configured language model reviews the transcript alongside the scorecard and retrieved guidance. For an assessed criterion, it must provide a quote and transcript segment reference. If that evidence cannot be verified, the criterion is marked as having insufficient evidence rather than receiving an unsupported score.
5. **Calculate and check results.** Application code calculates the score from eligible criteria. It also checks required disclosure phrases and records possible issues for review. Criteria marked not applicable or with insufficient evidence are left out of the score calculation.
6. **Review and approve.** A QA analyst checks the cited evidence, resolves possible findings, and approves or rejects the draft. Approved audits can then appear in analytics and support coaching conversations.

## Why the review step matters

Language models can make mistakes. SalesQA AI therefore keeps their output as a recommendation until a person reviews it. The application checks that cited quotes match the transcript and calculates scores in application code. Possible compliance issues are surfaced for review, rather than treated as confirmed violations automatically.

If the knowledge base is unavailable, the workflow records that retrieval was degraded instead of pretending it used company guidance. If no language model is configured, the system can produce a non-assessed draft rather than inventing criterion scores.

## Technology

- **Frontend:** React, TypeScript, and Vite
- **API and application:** Python, FastAPI, SQLAlchemy, and Alembic
- **Audit workflow:** LangGraph, with configurable Groq or Gemini model providers
- **Knowledge search:** ChromaDB and Sentence Transformers embeddings
- **Data and background jobs:** PostgreSQL, Redis, and Celery
- **Audio transcription and reports:** faster-whisper, FFmpeg, ReportLab, and openpyxl

## Run locally with Docker Compose

### Requirements

- Docker Desktop with Docker Compose
- An API key for Groq or Gemini if you want model-assisted audit drafts. The app can also run with the model provider set to `none`.

### Start the app

Create a local environment file and set a strong, private `SECRET_KEY`. To enable model-assisted drafts, set `LLM_PROVIDER` to `groq` or `gemini`, and configure `LLM_MODEL` and `LLM_API_KEY` as appropriate.

```powershell
Copy-Item .env.example .env
```

Then build and start the services:

```powershell
docker compose up -d --build
```

Create the first administrator account:

```powershell
docker compose exec api python -m app.cli create-admin --email admin@example.test --name "QA Admin" --password "Replace-With-A-Strong-Local-Password"
```

Replace the example email and password with your own. Keep `.env` private and never commit API keys or real call data to a public repository.

- **Web app:** http://localhost:5173
- **API documentation:** http://localhost:8000/docs

For development with hot reload:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

## Sample data

The repository includes synthetic examples for trying the workflow without using real customer calls:

- `sample_data/audio/` — synthetic call recording
- `sample_data/transcripts/` — example transcripts in text, CSV, and JSON formats
- `sample_data/scorecards/` — starter scorecard
- `sample_data/compliance_rules/` — starter compliance rules
- `knowledge_base/` — example sales guidance, product information, and disclosure material

All included recordings, transcripts, and documents are synthetic demo data.

## Current scope and limitations

- Speaker diarization is not integrated yet. Audio transcript segments may have an `unknown` speaker until a reviewer corrects them.
- The evaluation benchmark uses provisional synthetic labels. It is not evidence of production model accuracy; human-reviewed labels and reference audio/transcripts are needed for a meaningful benchmark.
- The manager natural-language assistant is not implemented in this MVP.

## Project notes

The backend tests are in `backend/tests/`, and the frontend tests are in `frontend/`. The evaluation harness and its notes are in `backend/evaluations/`.

For the project roadmap, see [the phases document](<md files/phases.md>).
