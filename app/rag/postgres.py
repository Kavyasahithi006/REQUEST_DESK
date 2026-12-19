from typing import Sequence

import psycopg
from pgvector.psycopg import register_vector

from app.rag.embeddings import EmbeddingClient
from app.rag.models import PolicyChunk, RetrievedCitation


class PostgresPolicyRepository:
    def __init__(self, database_url: str, embedding_client: EmbeddingClient) -> None:
        self.database_url = database_url
        self.embedding_client = embedding_client

    def upsert(self, chunks: Sequence[PolicyChunk]) -> None:
        if not chunks:
            return
        vectors = self.embedding_client.embed([chunk.text for chunk in chunks])
        with psycopg.connect(self.database_url) as connection:
            register_vector(connection)
            with connection.cursor() as cursor:
                for chunk, vector in zip(chunks, vectors, strict=True):
                    cursor.execute(
                        """
                        INSERT INTO policy_chunks
                            (chunk_id, document_id, document_version, title, text, page, embedding)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (chunk_id) DO UPDATE SET
                            document_id = EXCLUDED.document_id,
                            document_version = EXCLUDED.document_version,
                            title = EXCLUDED.title,
                            text = EXCLUDED.text,
                            page = EXCLUDED.page,
                            embedding = EXCLUDED.embedding
                        """,
                        (
                            chunk.chunk_id,
                            chunk.document_id,
                            chunk.document_version,
                            chunk.title,
                            chunk.text,
                            chunk.page,
                            vector,
                        ),
                    )

    def retrieve(self, query: str, top_k: int = 5) -> list[RetrievedCitation]:
        vector = self.embedding_client.embed([query])[0]
        with psycopg.connect(self.database_url) as connection:
            register_vector(connection)
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT chunk_id, document_id, document_version, title, text, page,
                           1 - (embedding <=> %s::vector) AS score
                    FROM policy_chunks
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (vector, vector, top_k),
                )
                rows = cursor.fetchall()

        return [
            RetrievedCitation(
                chunk=PolicyChunk(
                    chunk_id=row[0],
                    document_id=row[1],
                    document_version=row[2],
                    title=row[3],
                    text=row[4],
                    page=row[5],
                ),
                score=float(row[6]),
            )
            for row in rows
        ]
