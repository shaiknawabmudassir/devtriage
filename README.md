# devtriage

A local-first, async **FastAPI** service that triages saved articles, papers, repos, and dev notes into structured reading buckets (`read_now`, `reference`, `skip`) with tags and summaries. It uses a local **Ollama** model (`qwen3:8`) when available and falls back to deterministic rules when Ollama is offline or unreachable[cite: 2, 3].

## Architecture

Layered Controller → Service → DTO structure using a `src/` layout managed with `uv`[cite: 1, 2]:

```text
devtriage/
├── .dockerignore
├── .env.example
├── dockerfile
├── pyproject.toml
├── src/
│   └── devtriage/
│       ├── __init__.py
│       ├── config.py              # pydantic-settings (.env + OS env overrides) & RetryPolicy
│       ├── main.py                # FastAPI entrypoint & lifespan-managed httpx.AsyncClient
│       ├── resiliance.py          # Bounded per-attempt timeout, exponential backoff + jitter
│       ├── controllers/
│       │   └── triage_controller.py  # GET /health, POST /predict
│       ├── schema/
│       │   └── triage_dto.py      # Pydantic v2 request/response DTOs
│       └── services/
│           └── triage_service.py  # Ollama call + deterministic fallback rules
└── tests/
    ├── test_client_contract.py    # httpx contract, no-retry-on-4xx, 5xx fallback tests
    └── test_resiliance.py         # Unit tests for retry/backoff wrapper