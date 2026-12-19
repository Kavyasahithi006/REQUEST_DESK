from dataclasses import dataclass
import re

from app.rag.models import PolicyChunk, RetrievedCitation


@dataclass
class PolicyRetriever:
    chunks: tuple[PolicyChunk, ...]

    def retrieve(self, query: str, top_k: int = 5) -> list[RetrievedCitation]:
        query_terms = set(re.findall(r"[a-z0-9]+", query.lower()))

        def rank(chunk: PolicyChunk) -> tuple[int, str]:
            chunk_terms = set(re.findall(r"[a-z0-9]+", chunk.text.lower()))
            return (len(query_terms & chunk_terms), chunk.chunk_id)

        ranked = sorted(self.chunks, key=rank, reverse=True)
        maximum_overlap = max((rank(chunk)[0] for chunk in ranked), default=0)
        if maximum_overlap == 0:
            ranked = list(sorted(self.chunks, key=lambda chunk: chunk.chunk_id))

        return [
            RetrievedCitation(chunk=chunk, score=max(0.0, 1.0 - index * 0.01))
            for index, chunk in enumerate(ranked[:top_k])
        ]


def validate_citation(citation: RetrievedCitation, retrieved: list[RetrievedCitation]) -> bool:
    for candidate in retrieved:
        if candidate.chunk.chunk_id != citation.chunk.chunk_id:
            continue
        return (
            candidate.chunk.document_id == citation.chunk.document_id
            and candidate.chunk.document_version == citation.chunk.document_version
            and candidate.chunk.text == citation.chunk.text
            and candidate.chunk.page == citation.chunk.page
        )
    return False
