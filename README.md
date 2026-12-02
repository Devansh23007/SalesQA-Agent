# SalesQA AI

SalesQA AI is a human-reviewed sales call quality platform. It accepts call transcripts and audio, normalizes conversation data, and supports evidence-based QA audits, compliance review, coaching, and analytics. AI-generated evaluations are drafts until an authorized reviewer approves them.

## Local development

For Groq-backed call auditing, set `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, and your Groq key in the local `.env` `LLM_API_KEY` entry. Leave the key unset and choose `LLM_PROVIDER=none` to run without model scoring; audits then remain explicitly unassessed drafts.

Requirements: Python 3.11+, Node.js 20+, and Docker Compose.

To run the complete container stack, copy `.env.example` to `.env`, set a local secret, then run `docker compose up --build`. Create the first administrator from the API container with `docker compose exec api python -m app.cli create-admin --email admin@example.test --name "QA Admin" --password "Devansh007@23"`.

1. Copy `.env.example` to `.env` and replace `SECRET_KEY` with a random value.
2. Start local services: `docker compose up -d postgres chroma redis`.
3. Start the API from `backend`: `python -m venv .venv`, activate it, `pip install -e ".[audio,rag,reports]"`, then `alembic upgrade head` and `uvicorn app.main:app --reload`. Create the first admin with `python -m app.cli create-admin --email admin@example.test --name "QA Admin" --password "Devansh007@23"`.
4. In another `backend` shell, start the audio worker with `celery -A app.workers.celery_app.celery_app worker --loglevel=info --pool=solo`.
5. Start the UI from `frontend`: `npm install` then `npm run dev`.
6. Open the API docs at http://localhost:8000/docs and the UI at http://localhost:5173.

The development database credentials in Compose are for local use only. Never use them in a hosted environment. Audio processing requires FFmpeg and faster-whisper; speaker diarization is not enabled. An LLM provider is optional; until configured, audits are saved as explicit insufficient-evidence drafts. Use synthetic or explicitly authorized recordings.

## Project documents

The product requirements, architecture, UI design, engineering rules, development phases, and session handoff context are in the six root Markdown documents. Implementation follows `phases.md` in order.

## Current status

The local implementation now includes an authenticated FastAPI API, transcript/audio intake, scorecards and draft audits, approved-source retrieval, potential compliance flags, reviewer actions, basic analytics/report exports, and a connected React workspace. The initial scorecard is illustrative and all sample call/SOP/product content is synthetic.

## Verification and known limits

Run backend checks with `pip install -e "backend[dev]"` and `pytest backend/tests` from the project root. Run the UI check with `npm install` and `npm run build` from `frontend`. The execution environment used to prepare this project had no access to package registries, so those runtime checks have not been run here. `python -m compileall -q backend/app backend/migrations backend/tests` and `docker compose config --quiet` were run successfully.

Speaker diarization is not implemented. Configure `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` before expecting model-generated scores; without them the API stores an explicit insufficient-evidence draft. Team and representative screens, transcript correction UI, manager natural-language analytics, data-retention tooling, and measured WER/score agreement/RAG/compliance evaluation remain future work. The current LangGraph audit path is synchronous and does not persist per-node status. No live provider, database, vector index, worker, browser build, or deployment was exercised in this environment.
