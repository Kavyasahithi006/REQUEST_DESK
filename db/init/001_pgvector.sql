CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS policy_chunks (
    chunk_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    document_version TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    page INTEGER,
    embedding vector NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Cosine retrieval remains provider-neutral. A dimension-specific HNSW index
-- can be added after the embedding provider/dimension is finalized.

CREATE TABLE IF NOT EXISTS dead_letters (
    id UUID PRIMARY KEY,
    request_id TEXT NOT NULL,
    thread_id TEXT,
    category TEXT NOT NULL,
    safe_detail TEXT NOT NULL,
    replay_hint TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS dead_letters_request_id_idx
    ON dead_letters (request_id);
