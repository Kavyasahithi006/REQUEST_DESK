import pytest
from pydantic import ValidationError

from app.config import Settings


def test_local_sentence_transformers_is_the_default() -> None:
    settings = Settings(_env_file=None)

    assert settings.embedding_provider == "sentence-transformers"
    assert settings.local_embedding_model == "sentence-transformers/all-MiniLM-L6-v2"


def test_gemini_provider_requires_api_key() -> None:
    with pytest.raises(ValidationError, match="GOOGLE_API_KEY is required"):
        Settings(_env_file=None, embedding_provider="gemini")


def test_gemini_provider_rejects_blank_api_key() -> None:
    with pytest.raises(ValidationError, match="GOOGLE_API_KEY is required"):
        Settings(_env_file=None, embedding_provider="gemini", google_api_key=" ")


def test_gemini_provider_accepts_api_key() -> None:
    settings = Settings(
        _env_file=None,
        embedding_provider="gemini",
        google_api_key="test-key",
    )

    assert settings.embedding_provider == "gemini"
    assert settings.google_api_key is not None
