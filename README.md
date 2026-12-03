# SalesQA AI

SalesQA AI is a human-reviewed sales call quality workspace. It accepts audio and transcript uploads, creates evidence-based draft audits, tracks reviewer decisions, and reports approved results. AI output is advisory and is never an autonomous employee decision.

## Run with Docker Compose

Requirements: Docker Desktop with Compose, and a local `.env` copied from `.env.example`. Set a random `SECRET_KEY`; configure `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` if you want model-generated audit drafts. Keep `.env` private.

From the repository root:

```powershell
Copy-Item .env.example .env
# Edit .env and set a random SECRET_KEY and optional LLM settings.
docker compose up -d --build
docker compose exec api python -m app.cli create-admin --email admin@example.test --name "QA Admin" --password "Replace-With-A-Strong-Local-Password"
```

Open the UI at http://localhost:5173 and API docs at http://localhost:8000/docs. The local demo services use development credentials; do not reuse them in a hosted environment. Audio transcription requires the worker and FFmpeg, both included in the Compose setup.

## Run services from source

From the repository root, create and activate a virtual environment, then install the backend extras:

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

In a second shell, activate the same root virtual environment and start the worker from `backend`:

```powershell
Push-Location backend
..\.venv\Scripts\Activate.ps1
celery -A app.workers.celery_app.celery_app worker --loglevel=info --pool=solo
```

In a third shell, start the frontend:

```powershell
Set-Location frontend
npm install
npm run dev
```

For tests, run `..\.venv\Scripts\python.exe -m pytest tests` from `backend`. For the frontend production build, run `npm run build` from `frontend`.

## Current implementation

Implemented: authenticated API and roles, transcript and audio intake, persisted asynchronous jobs with retries and idempotency, approved-source retrieval, versioned scorecards, evidence-validated draft audits, deterministic compliance checks, reviewer approval and history, analytics and PDF/XLSX exports, and a React review workspace. Transcript text and speaker-role corrections are versioned; an audit tied to an older transcript revision cannot be approved.

Known gaps: speaker diarization is not configured; model-identified compliance flags are now evidence-validated but have not been evaluated against human labels; the optional manager natural-language assistant is not implemented. The sample evaluation labels are synthetic and provisional. Do not claim model quality based on them; human-reviewed labels, matched audio/reference transcripts for WER, labeled expected retrieval sources, and a hosted demo environment are still required for the Phase 10 release gate.

See [phases.md](phases.md) for phase-by-phase status and acceptance gates. The scorecard and sample calls are illustrative. Use only synthetic or explicitly authorized recordings and documents.
