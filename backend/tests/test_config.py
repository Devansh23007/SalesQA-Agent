import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_rejects_documented_placeholder_secret():
    with pytest.raises(ValidationError, match="secure value"):
        Settings(app_env="production", secret_key="replace-with-a-long-random-secret")


def test_development_allows_local_development_secret():
    assert Settings(app_env="development", secret_key="development-only-change-me").app_env == "development"
