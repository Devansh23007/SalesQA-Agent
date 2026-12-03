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
    frontend_origin: str = "http://localhost:5173"
    chroma_url: str = "http://localhost:8001"
    redis_url: str = "redis://localhost:6379/0"
    transcription_model: str = "small"
    llm_provider: str = "none"
    llm_model: str = ""
    llm_api_key: str | None = None
    llm_input_cost_per_million: float | None = None
    llm_output_cost_per_million: float | None = None
    redact_pii_before_llm: bool = True
    chroma_collection: str = "salesqa_knowledge"

    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[3] / ".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secret(self):
        if self.app_env == "production" and self.secret_key == "development-only-change-me":
            raise ValueError("SECRET_KEY must be set to a secure value in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
