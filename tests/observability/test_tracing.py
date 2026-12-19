from app.config import Settings
from app.observability.tracing import TraceClient, redact_metadata


def test_disabled_trace_client_is_inert() -> None:
    client = TraceClient(Settings(_env_file=None, langfuse_enabled=False))

    client.emit("request", {"request_text": "Refund request"})

    assert client.client is None


def test_metadata_redacts_secret_keys_and_inline_tokens() -> None:
    metadata = redact_metadata({
        "api_key": "sensitive-value",
        "authorization": "Bearer sensitive-token",
        "summary": "password=another-secret",
        "request_id": "request-123",
    })

    assert metadata["api_key"] == "[REDACTED]"
    assert metadata["authorization"] == "[REDACTED]"
    assert "another-secret" not in metadata["summary"]
    assert metadata["request_id"] == "request-123"
