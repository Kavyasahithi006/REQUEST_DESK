from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


EmbeddingProvider = Literal["sentence-transformers", "gemini"]
ProviderMode = Literal["auto", "live", "demo"]

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Refund and Purchase Request Desk"
    environment: Literal["development", "test", "production"] = "development"
    embedding_provider: EmbeddingProvider = "sentence-transformers"
    local_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    gemini_embedding_model: str = "gemini-embedding-001"
    google_api_key: SecretStr | None = None
    database_url: str = "postgresql://requestdesk:requestdesk@127.0.0.1:5432/requestdesk"
    embedding_dimension: int = Field(default=384, ge=1, le=4096)
    rag_top_k: int = Field(default=5, ge=1, le=50)
    max_graph_steps: int = Field(default=12, ge=1, le=100)
    tool_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    tool_retry_count: int = Field(default=2, ge=0, le=5)
    tool_backoff_seconds: float = Field(default=0.25, ge=0, le=10)
    primary_model_provider: Literal["anthropic", "gemini", "groq"] = "anthropic"
    fallback_model_provider: Literal["gemini", "groq"] = "gemini"
    provider_mode: ProviderMode = "auto"
    anthropic_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    anthropic_model: str = "claude-sonnet-4-20250514"
    gemini_model: str = "gemini-2.5-flash"
    groq_model: str = "llama-3.3-70b-versatile"
    model_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    approval_subject_required: bool = True
    langfuse_enabled: bool = False
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_host: str | None = None
    request_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    dead_letter_enabled: bool = True
    evaluation_cost_per_1k_input_tokens_usd: float = Field(default=0.0, ge=0)
    evaluation_cost_per_1k_output_tokens_usd: float = Field(default=0.0, ge=0)


    @model_validator(mode="after")
    def require_gemini_key(self) -> "Settings":
        if self.embedding_provider == "gemini" and (
            self.google_api_key is None
            or not self.google_api_key.get_secret_value().strip()
        ):
            raise ValueError("GOOGLE_API_KEY is required when EMBEDDING_PROVIDER=gemini")
        return self

    @property
    def use_demo_provider(self) -> bool:
        return self.provider_mode == "demo" or (
            self.provider_mode == "auto" and self.environment == "test"
        )
    


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
