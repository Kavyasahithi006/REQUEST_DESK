# Project Instructions

- Use Python with explicit types at public and cross-module boundaries. Validate external data with Pydantic; avoid `Any` unless an integration boundary makes it unavoidable and documented.
- Keep LangGraph nodes small and independently testable. Add or update tests for every node, including success, validation failure, and relevant retry/error paths.
- Never hardcode credentials, tokens, private URLs, or production data. Read secrets and environment-specific values from validated configuration; keep placeholders only in `.env.example`.
- Keep changes focused and commits small, with one coherent purpose per commit. Do not commit generated secrets, local databases, or real request data.
- Update README at the end of every phase with setup, behavior, commands, and any operational/configuration changes.
- Preserve request and approval auditability. Do not let the model approve its own recommendation or bypass the high-risk human-review interrupt.
- Validate citations against retrieved policy chunks and distinguish policy citations from tool evidence. Never claim a side effect succeeded without confirmed tool evidence.
- Bound retries, timeouts, and graph steps. Test fallback, tool failure, and dead-letter behavior; do not silently treat failures as success.
- Keep tests and evaluations deterministic by default. CI must not require live paid-model credentials; use fakes/mocks for repeatable checks.
- Redact secrets and sensitive data from logs and traces. Do not expose hidden chain-of-thought; return a concise evidence-based rationale.