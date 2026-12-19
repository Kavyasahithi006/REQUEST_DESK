from abc import ABC, abstractmethod

from app.config import Settings


class EmbeddingClient(ABC):
    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError


class SentenceTransformerEmbedding(EmbeddingClient):
    def __init__(self, model_name: str) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "Install local embeddings with: uv sync --extra local-embeddings"
            ) from exc
        self.model = SentenceTransformer(model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(texts, normalize_embeddings=True)
        return [vector.tolist() for vector in vectors]


class GeminiEmbedding(EmbeddingClient):
    def __init__(self, model_name: str, api_key: str) -> None:
        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError(
                "Install Gemini embeddings with: uv sync --extra gemini-embeddings"
            ) from exc
        self.model_name = model_name
        self.client = genai.Client(api_key=api_key)

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self.client.models.embed_content(
            model=self.model_name,
            contents=texts,
        )
        return [list(item.values) for item in response.embeddings]


def create_embedding_client(settings: Settings) -> EmbeddingClient:
    if settings.embedding_provider == "gemini":
        if settings.google_api_key is None:
            raise RuntimeError("GOOGLE_API_KEY is required for Gemini embeddings")
        return GeminiEmbedding(
            settings.gemini_embedding_model,
            settings.google_api_key.get_secret_value(),
        )
    return SentenceTransformerEmbedding(settings.local_embedding_model)
