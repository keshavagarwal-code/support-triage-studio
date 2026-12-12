# Support Triage Studio

A configurable AI support-triage agent platform. The agent is generic —
**everything customer-specific lives in a config, editable in a UI, with
no code changes to onboard a new team.**

Sample domain: **Northbeam Messaging**, a fictional B2B messaging platform
(sample data only, no real customers, no secrets). Tickets cover message
delivery failures, API/webhook errors, template/policy rejections,
account/billing, abuse/spam and feature requests.

## 30-second demo

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src python scripts/demo.py        # 3 tickets, no keys, MockLLM
PYTHONPATH=src uvicorn support_triage_studio.app:app --port 8000
# open http://localhost:8000/ui
```

Or `docker compose up --build` and open the same URL.

## What it does

A ticket goes through: **extract identifiers** (config regexes) →
**categorise** (deterministic TF-IDF overlap against the configured
taxonomy, ranked with a margin) → **select tools** (by category +
identifiers present) → **decide** answer vs handover → **draft a reply
grounded only in tool evidence**, or a handover summary.

## Who configures what

| Role | Configures | Where |
|---|---|---|
| Support lead | Categories, examples, severity, escalation rule | Taxonomy tab / `data/configs/default.yaml` |
| Support lead | Identifier regexes (+ live test string) | Identifiers tab |
| Engineer | Tools: URL, auth, inputs, mock response | Tools tab |
| QA / anyone | Scenarios: ticket + expected category / identifiers / tools / outcome | Scenarios tab |

Escalation rules: `auto_answer`, `handover_if_no_evidence`, `handover`
(billing and abuse always hand over in the default config).

## Architecture

```
ticket -> identifiers.py -> taxonomy.py -> tools.py (mock or HTTP)
       -> agent.py (decision rules) -> llm.py (MockLLM / OpenAI-compatible)
       -> guardrails.py (PII redaction, disallowed topics, length cap)
       -> app.py (FastAPI: /triage /config /scenarios /tools /ui)
```

See [docs/architecture.md](docs/architecture.md),
[docs/config-guide.md](docs/config-guide.md) (onboarding walkthrough with a
worked example) and [docs/deployment.md](docs/deployment.md).

## Config model

`StudioConfig` (Pydantic, `src/support_triage_studio/config.py`):
`Category` (name, description, 3–5 examples, severity, escalation_rule),
`IdentifierDef` (name, regex, description, test_string),
`ToolDef` (name, method, url_template, auth_type, input_mapping,
mock_response, enabled), `GuardrailSettings`, `PromptSettings`.
Validation rejects duplicate names, categories with <2 examples, regexes
that don't compile, test strings that don't match, and tool mappings that
reference unknown identifiers or categories.

## Eval results (real run, MockLLM)

`python evals/run_evals.py` — 26 scenarios in `data/scenarios.json`.
Full table: [evals/results.md](evals/results.md).

| Metric | Value |
|---|---|
| Categorisation accuracy | 1.000 (26/26) |
| Identifier micro-F1 | 1.000 (P 1.000, R 1.000) |
| Tool-selection accuracy (exact set) | 1.000 (26/26) |
| Escalation / outcome accuracy | 1.000 (26/26) |
| Grounded-answer rate | 1.000 (16/16 answers) |

Identifier F1 is 1.000 for every entity (account_id, error_code,
message_id, phone_number, template_name, webhook_id).

## Design decisions

- **Deterministic core, LLM at the edge.** Categorisation and tool
  selection are rules/TF-IDF, so they're reproducible and testable. The
  LLM only drafts wording from tool evidence — it never invents a status,
  balance or template decision.
- **Mock-first tools.** Tests, demo and evals run with zero network and
  zero keys. The real httpx executor (timeout, typed errors) is only used
  when mock is disabled.
- **Grounded or hand over.** An answer requires tool evidence (except
  `auto_answer` categories like feature requests). Otherwise the agent
  hands over with category, identifiers, tools tried and the reason.
- **PII stays out of logs.** Tickets are redacted before structured JSON
  logging; traces keep only category, outcome and identifiers.

## Limitations

- The 1.000 eval scores are on a **curated 26-scenario suite written
  against the default config** — they prove the pipeline and the config
  agree, not that it generalises to real tickets. Held-out, real-world
  tickets would score lower, especially the TF-IDF classifier on
  paraphrased or multi-issue tickets.
- The classifier is keyword overlap, not embeddings: it needs examples
  written in the customer's own words, and a single shared token never
  counts as confident (≥2 distinct matches required).
- Mock tool data is fictional; the real HTTP executor has no retries,
  caching or auth-token refresh, and there is no persistence beyond files
  on disk (no DB, queue or multi-user editing).
- The vague-ticket scenario (S21) still returns a best-guess category —
  only its outcome (handover) is meaningful.
