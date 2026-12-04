from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "SalesQA AI"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = Field(default="development-only-change-me", min_length=16)
    access_token_expire_minutes: int = 60
    database_url: str = "sqlite:///./salesqa.db"
    upload_dir: str = "./data/uploads"
    max_upload_size_mb: int = 50
    max_audio_duration_seconds: int = 3600
    max_audit_transcript_chars: int = 60000
    max_transcript_chars: int = 100000
    max_audits_per_user_per_day: int = Field(default=20, ge=1)
    max_knowledge_documents_per_user: int = Field(default=100, ge=1)
    auth_register_limit_per_hour: int = Field(default=5, ge=1)
    auth_login_limit_per_15_minutes: int = Field(default=10, ge=1)
    min_approval_coverage_percent: float = Field(default=50, ge=0, le=100)
    frontend_origin: str = "http://localhost:5173"
    chroma_url: str = "http://localhost:8001"
    redis_url: str = "redis://localhost:6379/0"
    transcription_model: str = "small"
    transcription_device: str = "cpu"
    transcription_compute_type: str = "int8"
    transcription_language: str | None = None
    llm_provider: str = "none"
    llm_model: str = ""
    llm_api_key: str | None = None
    llm_input_cost_per_million: float | None = None
    llm_output_cost_per_million: float | None = None
    redact_pii_before_llm: bool = True
    chroma_collection: str = "salesqa_knowledge"
    rag_min_relevance: float = Field(default=0.3, ge=0, le=1)
    job_stale_after_minutes: int = Field(default=120, ge=15, le=1440)

    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[3] / ".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secret(self):
        placeholders = {"development-only-change-me", "replace-with-a-long-random-secret", "changeme", "change-me", "your-secret-key"}
        if self.app_env.casefold() != "development" and (self.secret_key.strip().casefold() in placeholders or len(self.secret_key.strip()) < 32):
            raise ValueError("SECRET_KEY must be set to a secure value in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
