# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg build-essential && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependency-first layer: CPU-only PyTorch avoids ~2.5GB of CUDA libraries
COPY backend/pyproject.toml /app/backend/pyproject.toml
RUN mkdir -p /app/backend/app && touch /app/backend/app/__init__.py
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --index-url https://download.pytorch.org/whl/cpu torch && \
    pip install -e "/app/backend[audio,rag,reports]"

# Application code & data copied last so edits rebuild in seconds
COPY backend/app /app/backend/app
COPY backend/migrations /app/backend/migrations
COPY backend/alembic.ini /app/backend/alembic.ini
COPY sample_data /app/sample_data

WORKDIR /app/backend
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
