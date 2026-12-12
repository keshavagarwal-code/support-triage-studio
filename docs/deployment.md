# Deployment

## Local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src uvicorn support_triage_studio.app:app --reload --port 8000
# UI: http://localhost:8000/ui   API: http://localhost:8000/health
```

## Docker

```bash
docker compose up --build
# UI: http://localhost:8000/ui
```

`data/` is mounted as a volume in compose, so config/scenario edits made
in the UI survive container restarts.

## Environment

No secrets are required. The default path (MockLLM + mock tools) needs
nothing. To enable the real LLM client, copy `.env.example` to `.env` and
set `LLM_API_KEY` (and optionally `LLM_BASE_URL` / `LLM_MODEL`).
The real client is OpenAI-compatible; it is never used by tests, demo or evals.

## CI

`.github/workflows/ci.yml` runs `ruff check`, `pytest` and
`python evals/run_evals.py` on every push / PR. The eval step regenerates
`evals/results.md`, so a config change that breaks scenarios fails CI.
