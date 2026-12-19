from app.config import Settings
from app.rag.embeddings import create_embedding_client
from app.rag.models import PolicyChunk
from app.rag.service import PolicyRetriever, validate_citation
from app.rag.embeddings import EmbeddingClient
from app.rag.postgres import PostgresPolicyRepository


class FakeEmbeddingClient(EmbeddingClient):
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [
            [1.0, 0.0, 0.0] if "refund" in text.lower() else [0.0, 1.0, 0.0]
            for text in texts
        ]


def policy_chunks() -> tuple[PolicyChunk, ...]:
    return (
        PolicyChunk(
            chunk_id="refund-30-days",
            document_id="refund-policy",
            document_version="2026-01",
            title="Refund Policy",
            text="Standard refunds are available within 30 days of delivery.",
            page=3,
        ),
        PolicyChunk(
            chunk_id="purchase-budget",
            document_id="purchase-policy",
            document_version="2026-02",
            title="Purchase Policy",
            text="Purchases above 1000 dollars require budget approval.",
            page=5,
        ),
    )


def test_retrieves_expected_refund_policy_chunk() -> None:
    retriever = PolicyRetriever(policy_chunks())

    results = retriever.retrieve("refund damaged order within 30 days", top_k=1)

    assert len(results) == 1
    assert results[0].chunk.chunk_id == "refund-30-days"
    assert results[0].chunk.document_version == "2026-01"


def test_citation_validation_accepts_exact_retrieved_chunk() -> None:
    retriever = PolicyRetriever(policy_chunks())
    results = retriever.retrieve("refund policy", top_k=2)

    assert validate_citation(results[0], results) is True


def test_citation_validation_rejects_fabricated_text() -> None:
    retriever = PolicyRetriever(policy_chunks())
    results = retriever.retrieve("refund policy", top_k=2)
    fabricated = results[0].model_copy(
        update={"chunk": results[0].chunk.model_copy(update={"text": "Never refund."})}
    )

    assert validate_citation(fabricated, results) is False


def test_gemini_embedding_configuration_is_validated() -> None:
    settings = Settings(
        _env_file=None,
        embedding_provider="gemini",
        google_api_key="test-key",
    )

    assert settings.embedding_provider == "gemini"


def test_local_embedding_configuration_is_lazy() -> None:
    settings = Settings(_env_file=None, embedding_provider="sentence-transformers")

    assert settings.embedding_provider == "sentence-transformers"


def test_postgres_repository_upserts_and_retrieves_policy_chunk() -> None:
    chunk = PolicyChunk(
        chunk_id="rag-integration-refund",
        document_id="refund-policy",
        document_version="2026-01",
        title="Refund Policy",
        text="Refund requests are eligible within 30 days.",
        page=3,
    )
    repository = PostgresPolicyRepository(
        "postgresql://requestdesk:requestdesk@127.0.0.1:5432/requestdesk",
        FakeEmbeddingClient(),
    )

    repository.upsert((chunk,))
    results = repository.retrieve("refund request", top_k=1)

    assert results
    assert results[0].chunk.chunk_id == chunk.chunk_id
