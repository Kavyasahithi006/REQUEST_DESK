import re
from typing import Any

from app.config import Settings


_SECRET_PATTERN = re.compile(
    r"(?i)(api[_ -]?key|token|password|secret|authorization)(?:\s*[=:]\s*)[^\s,;]+"
)


def redact_metadata(value: Any) -> Any:
    if isinstance(value, str):
        return _SECRET_PATTERN.sub(r"\1=[REDACTED]", value)
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if any(part in key.lower() for part in ("key", "token", "secret", "password", "authorization")) else redact_metadata(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_metadata(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_metadata(item) for item in value)
    return value


class TraceClient:
    def __init__(self, settings: Settings) -> None:
        self.enabled = settings.langfuse_enabled
        self.client: Any | None = None
        if not self.enabled:
            return
        if settings.langfuse_public_key is None or settings.langfuse_secret_key is None:
            raise RuntimeError("Langfuse public and secret keys are required when tracing is enabled")
        try:
            from langfuse import Langfuse
        except ImportError as exc:
            raise RuntimeError("Install observability support with: uv sync --extra langfuse") from exc
        self.client = Langfuse(
            public_key=settings.langfuse_public_key.get_secret_value(),
            secret_key=settings.langfuse_secret_key.get_secret_value(),
            host=settings.langfuse_host,
        )

    def emit(self, name: str, metadata: dict[str, Any]) -> None:
        if self.client is None:
            return
        self.client.trace(name=name, metadata=redact_metadata(metadata))
