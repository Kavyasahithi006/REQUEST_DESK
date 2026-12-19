# Refund and Purchase Request Desk

A policy-grounded internal assistant for refund and purchase requests. The architecture and full requirements are in [SPEC.md](SPEC.md).

## Run the website

For the full app with PostgreSQL, first open Docker Desktop and wait until its engine shows as running. From this project directory run:

```powershell
docker info
docker compose up --build --wait
```

Open **http://localhost:8000/** for the Request Desk, **http://localhost:8000/docs** for API documentation, or **http://localhost:8000/ready** to verify PostgreSQL connectivity. Keep this terminal open while using the app. Stop the containers with `docker compose down`.

API keys are not needed for the browser demo or offline evaluation. For live evaluation, copy `.env.example` to `.env` in the project root and enter keys there; `.env` is ignored by Git. Never put keys in source files or commit `.env`.

For a locally installed PostgreSQL instance, run `uv run --extra dev -- uvicorn app.main:app --host 127.0.0.1 --port 8000` and open **http://127.0.0.1:8000/**. The app now needs PostgreSQL at startup for its graph checkpointer; without a database, use `docker compose up --build --wait`. The workbench includes request submission, structured graph results, approval queue, and browser-local recent activity.

## Phase 1: Run the service

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/health` for liveness, `http://127.0.0.1:8000/ready` for current readiness, or `http://127.0.0.1:8000/docs` for the API schema.

Run the Phase 1 checks:

```powershell
python -m pytest -q tests/api/test_health.py tests/config/test_settings.py
```

## Configuration

Settings are validated from environment variables and an optional local `.env` file. `.env.example` contains safe placeholders; do not commit `.env` or credentials.

- `APP_NAME`: API title.
- `ENVIRONMENT`: `development`, `test`, or `production`.
- `EMBEDDING_PROVIDER`: `sentence-transformers` (default, local) or `gemini`.
- `LOCAL_EMBEDDING_MODEL`: local model name; defaults to `sentence-transformers/all-MiniLM-L6-v2`.
- `GEMINI_EMBEDDING_MODEL`: Gemini model name; defaults to `gemini-embedding-001`.
- `GOOGLE_API_KEY`: required only when `EMBEDDING_PROVIDER=gemini`.

Phase 1 validates embedding configuration but does not download or call an embedding model. The actual embedding adapter and vector retrieval arrive with the RAG phase. Install the matching optional dependency when that adapter is implemented: `.[local-embeddings]` or `.[gemini-embeddings]`.

## Phase 2: Interpret a request

Interpret and plan a request without an external model:

```powershell
uv run --extra dev -- pytest -q tests/contracts tests/graph/test_intake_plan.py
```

Send a request through the local API:

```powershell
uv run --extra dev -- uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/v1/requests -ContentType 'application/json' -Body '{"user_id":"user-123","text":"Please refund order ORD-42 because it arrived damaged."}'
```

The interpreter validates the payload, classifies it as refund/purchase/ambiguous, assigns low/medium/high risk, marks high-risk requests for approval, and returns a four-step plan. Values of $1,000 or more and policy-override terms are high risk. This deterministic phase does not call a language model or LangGraph yet.

## Phase 3: LangGraph state machine

Run the Phase 3 graph and checkpoint tests:

```powershell
uv run --extra dev -- pytest -q tests/graph
```

The graph uses Pydantic `RequestGraphState`, typed service dependencies, and Postgres checkpoint persistence in the app. Its nodes follow the SPEC lifecycle: intake, plan, policy retrieval, evidence gathering, structured drafting, grounding validation, optional one-time regeneration, approval/escalation, guarded tool execution, failure/DLQ, and finalization. `MemorySaver` is used only in graph unit tests.

High-risk requests always pause regardless of confidence. Ticket creation can occur only after a recorded human approval, and a rejected or grounding-escalated request does not execute that side effect. Graph work is bounded by `MAX_GRAPH_STEPS`.

## Phase 4: Policy RAG

Start pgvector locally:

```powershell
docker compose up -d --wait db
uv run --extra dev -- pytest -q tests/rag
```

The database is initialized by [db/init/001_pgvector.sql](db/init/001_pgvector.sql) with the `vector` extension and `policy_chunks` table. Phase 4 supports provider-neutral policy chunks, exact cosine retrieval, citation validation, and PostgreSQL upsert/retrieve with a supplied embedding client.

Embedding provider selection remains configuration-based:

- `sentence-transformers` is the default and loads the configured local model lazily.
- `gemini` requires `GOOGLE_API_KEY` and uses the configured Gemini embedding model.
- `DATABASE_URL` sets PostgreSQL connection information and defaults to the Compose credentials.

Install optional providers with `uv sync --extra local-embeddings` or `uv sync --extra gemini-embeddings`. RAG tests use fake embeddings and pass without downloading a model or calling Gemini; the live integration test requires the Docker database.

## Phase 5: Mock business tools

Run the typed tool adapter tests:

```powershell
uv run --extra dev -- pytest -q tests/tools
```

Phase 5 provides typed schemas and mock implementations for `get_order_status`, `check_budget`, and `create_ticket`. Tool calls have a configured timeout, bounded transient retries with exponential backoff, permanent-failure handling, and normalized `ToolEvidence`. Ticket creation is idempotent by `request_id` and returns `duplicate` when the same side effect is repeated.

- `TOOL_TIMEOUT_SECONDS`: per-call timeout, default `5.0`.
- `TOOL_RETRY_COUNT`: maximum retries after the first attempt, default `2`.
- `TOOL_BACKOFF_SECONDS`: initial backoff, default `0.25`; retry delay doubles between attempts.

Tool failures are evidence, not successful outcomes. External APIs are deferred to adapter replacement; the current implementation remains deterministic and credential-free.

## Phase 6: Model orchestration and grounding

Run offline provider and grounding tests:

```powershell
uv run --extra dev -- pytest -q tests/models tests/graph/test_grounding.py
```

Phase 6 adds structured Pydantic decisions, lazy Anthropic/Gemini/Groq adapters, primary-to-fallback generation, and a grounding gate. Provider SDKs are optional; tests use fake providers and do not require paid credentials.

- `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, or `GROQ_API_KEY`: required only for the corresponding provider at generation time.
- `PRIMARY_MODEL_PROVIDER`: `anthropic` (default), `gemini`, or `groq`.
- `FALLBACK_MODEL_PROVIDER`: `gemini` (default) or `groq`.
- `ANTHROPIC_MODEL`, `GEMINI_MODEL`, `GROQ_MODEL`: provider model names.
- `MODEL_TIMEOUT_SECONDS`: per-provider generation timeout.

Citation validation and the LLM-judge protocol use the same retrieved-chunk contract. A failed first grounding check may regenerate exactly once; a second failure returns an escalation result rather than a successful decision.

Install live providers explicitly: `uv sync --extra anthropic`, `uv sync --extra gemini`, or `uv sync --extra groq`.

## Phase 7: Human approval

Run approval and Postgres checkpoint tests:

```powershell
uv run --extra dev -- pytest -q tests/approval tests/graph
```

Phase 7 uses LangGraph interrupts for high-risk requests, idempotent `/approve` and `/reject` endpoints, and a Postgres-backed LangGraph checkpointer. Approval endpoints resume the original request thread. A rejected request cannot pass the approval gate. An approved request records the human subject and comment before side-effect execution may proceed.

The `/approve` and `/reject` actions require a subject. Reusing the same decision is stable; conflicting approval after rejection or rejection after approval returns HTTP 409.

Start pgvector/PostgreSQL and verify persisted checkpoint setup with:

```powershell
docker compose up -d --wait db
uv run --extra dev -- pytest -q tests/approval/test_postgres_checkpoint.py
```

Authentication and authorization of real approvers remains part of production deployment hardening.

## Phase 8: Evaluation and observability

Run the 36-case offline golden set (no model keys required):

```powershell
uv run --extra dev -- python -m app.evaluation.run --mode offline --golden-set tests/fixtures/golden_requests.jsonl
```

For live evaluation, set provider keys in `.env`, start Docker/PostgreSQL, and run (this is never run by CI):

```powershell
uv run --extra dev -- python -m app.evaluation.run --mode live --golden-set tests/fixtures/golden_requests.jsonl
```

With defaults, live mode needs `ANTHROPIC_API_KEY` and `GOOGLE_API_KEY` (Gemini fallback). For Gemini embeddings set `EMBEDDING_PROVIDER=gemini` and provide `GOOGLE_API_KEY`; for local embeddings install `uv sync --extra local-embeddings`. The website Compose profile remains deterministic demo mode and does not call paid model APIs.

Add `--json` for machine-readable case and summary output. Every run writes `reports/eval_latest.json` and `reports/eval_latest.md`; reports include mode, models, per-case expected/actual decisions and failures, latency/cost assumptions, and the approval override numerator/denominator.

Cases execute through the real LangGraph with deterministic fake providers and tools. Retrieval, groundedness, tool-call accuracy, task success, latency, and approval overrides are calculated from each graph result. The fake providers incur `$0` model cost and do not claim live-provider pricing.

Langfuse is optional:

```powershell
uv sync --extra langfuse
```

Set `LANGFUSE_ENABLED=true` plus public/secret keys and `LANGFUSE_HOST` to emit traces. Metadata is redacted for secret-key names and inline secret/token values. No request text or credentials are sent by the default disabled trace client.

## Phase 9: Production packaging and CI

Build and start the complete app plus pgvector stack:

```powershell
docker compose up --build --wait
```

Verify the deployed service:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/health
Invoke-RestMethod -Uri http://127.0.0.1:8000/ready
```

Docker builds [Dockerfile](Dockerfile) and runs FastAPI with uvicorn. [docker-compose.yml](docker-compose.yml) adds the app service, pgvector/PostgreSQL, persistent storage, dependency health checks, and host port 8000. `/ready` verifies both application startup and PostgreSQL connectivity.

Run the local acceptance suite:

```powershell
uv run --extra dev -- pytest -q
uv run --extra dev -- python -m app.evaluation.run --golden-set tests/fixtures/golden_requests.jsonl
```

GitHub Actions in [.github/workflows/ci.yml](.github/workflows/ci.yml) installs with uv, runs pytest, and runs the offline golden-set evaluation. Paid model credentials are not required for CI.

Dead-letter records are written to PostgreSQL by [app/failure/dead_letter.py](app/failure/dead_letter.py). Records contain request/thread IDs, a safe failure category/detail, and replay guidance. Secrets and raw request content must not be stored in traces or DLQ detail fields.

## Phase status

The completed milestones add typed request interpretation, a bounded SPEC-routed LangGraph, pgvector policy retrieval, typed mock tools, structured provider output and grounding checks, interrupt/resume approval, graph-backed evaluation, and Docker/CI deployment. `LEARNING_NOTES.md` records design choices as the project progresses.
