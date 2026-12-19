from pydantic import BaseModel, ConfigDict, Field

class PolicyChunk(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(min_length=1, max_length=128)
    document_id: str = Field(min_length=1, max_length=128)
    document_version: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=256)
    text: str = Field(min_length=1, max_length=20_000)
    page: int | None = Field(default=None, ge=1)


class RetrievedCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk: PolicyChunk
    score: float = Field(ge=-1, le=1)
