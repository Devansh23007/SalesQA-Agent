# SalesQA AI

**SalesQA AI** is a human-reviewed sales call auditing and coaching platform. Instead of letting an LLM hand out unverified scores, it pairs a controlled **LangGraph** audit pipeline with deterministic scoring, strict transcript-evidence checks, and a human review workflow.

AI output is always treated as an **advisory draft**—an authorized QA analyst reviews the evidence, confirms or dismisses compliance flags, and approves the final score before it ever counts toward team analytics.

---

## How the Agent Works

Whether you upload an **audio recording** (`.wav`, `.mp3`, `.m4a`) or a **text transcript** (`.txt`, `.csv`, `.json`), both converge into a single `CanonicalTranscript` format and flow through a 6-step LangGraph pipeline:

1. **Normalize** — Validates transcript segments, speaker roles (`sales_rep`, `customer`, `other`, `unknown`), and timestamps without ever inventing missing metadata.
2. **Retrieve (RAG)** — Queries ChromaDB (`all-MiniLM-L6-v2` embeddings) for **approved**, in-date company documents (SOPs, product specs, scripts, objection guides, compliance rules). If the vector store is unavailable, the step is marked `degraded` rather than failing silently.
3. **Audit** — Calls your configured LLM provider (**Groq** or **Gemini**, or `none` for a safe non-assessed draft) with the scorecard criteria, active compliance rules, and retrieved passages. Every `assessed` criterion must cite real transcript `segment_ids` and verbatim quotes—unverifiable quotes are downgraded to `insufficient_evidence` (`score: null`).
4. **Validate & Score** — Deterministic Python calculates the overall percentage, excluding `insufficient_evidence` and `not_applicable` criteria from the denominator so missing context doesn't skew scores.
5. **Compliance** — Runs deterministic exact-phrase checks for required disclosures and merges evidence-validated model-suggested flags as `potential` findings for human review.
6. **Feedback** — Builds structured coaching strengths and next-step improvements tied directly to the observed criteria.

### Key Guardrails
- **Transcript Revision Locking**: Editing a transcript increments `transcript_revision` and archives the previous version. Any draft audit tied to an older revision is blocked from approval (`409 Conflict`) until re-run.
- **Role-Based Access**: Enforces `admin`, `qa_analyst`, and `sales_manager` permissions (managers only see their own team's data).
- **Idempotent Async Jobs**: Transcription and auditing run in Celery + Redis with `Idempotency-Key` deduplication, per-node progress tracking, and bounded retries.

---

## Tech Stack

- **Backend**: Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL
- **Agent & RAG**: LangGraph, ChromaDB, Sentence Transformers (`all-MiniLM-L6-v2`), Groq / Gemini HTTP adapters
- **Audio & Reports**: Celery, Redis, `faster-whisper` + FFmpeg, ReportLab (PDF), `openpyxl` (XLSX)
- **Frontend**: React 19, TypeScript, Vite

---

## Quick Start (Docker Compose)

Copy `.env.example` to `.env`, set a random `SECRET_KEY`, and optionally configure `LLM_PROVIDER` (`groq` or `gemini`), `LLM_MODEL`, and `LLM_API_KEY`:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

Create your first administrator account (this also seeds the starter 8-criterion scorecard):

```powershell
docker compose exec api python -m app.cli create-admin --email admin@example.test --name "QA Admin" --password "Replace-With-A-Strong-Local-Password"
```

- **Web UI**: http://localhost:5173
- **API Docs (Swagger)**: http://localhost:8000/docs

### Hot-Reload Development Mode

When actively editing backend or frontend code, use the dev override so changes reload immediately without rebuilding images:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

---

## Running From Source

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e "backend[audio,rag,reports,dev]"
docker compose up -d postgres chroma redis
Push-Location backend
alembic upgrade head
python -m app.cli create-admin --email admin@example.test --name "QA Admin" --password "Replace-With-A-Strong-Local-Password"
uvicorn app.main:app --reload
```

Start the Celery worker in a second terminal (from `backend/`):

```powershell
..\.venv\Scripts\Activate.ps1
celery -A app.workers.celery_app.celery_app worker --loglevel=info --pool=solo
```

Start the frontend in a third terminal (from `frontend/`):

```powershell
npm install
npm run dev
```

---

## Included Sample Data

Ready-to-test synthetic files are included so you can try every workflow right away:

- **Knowledge Base** (`knowledge_base/`): `compliance/sample_disclosure.txt`, `products/sample_product.txt`, `sales_sop/first_call_sop.txt`, `sales_scripts/discovery_script.txt`, `objection_handling/pricing_and_timing_objections.txt`
- **Transcripts** (`sample_data/transcripts/`): `sample_call.csv`, `sample_call.txt`, `synthetic_first_call.json`
- **Audio** (`sample_data/audio/`): `synthetic_call.wav`
- **Scorecard & Compliance** (`sample_data/`): `scorecards/initial.json`, `compliance_rules/initial_rules.json`

---

## Tests

```powershell
# Backend (36 unit & workflow tests)
Push-Location backend
..\.venv\Scripts\python.exe -m pytest tests -v

# Frontend production build check
Push-Location frontend
npm run build
```

---

## Current Limitations

- **Speaker diarization** (`pyannote.audio`) is not wired yet; audio segments default to `unknown` speaker until corrected by a reviewer.
- **Evaluation benchmark** (`backend/evaluations/`) currently uses provisional synthetic labels; human-reviewed QA labels, expected RAG source lists, and audio/reference pairs for WER are needed before claiming model accuracy.
- **Manager natural-language assistant** is not implemented in the MVP.

See [phases.md](phases.md) for the full phase-by-phase roadmap and release gates. All included recordings, transcripts, and documents are synthetic demo data.
