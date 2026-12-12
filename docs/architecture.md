# Architecture

```
ticket text
  -> identifiers.py   (config regexes, dedupe, confidence)
  -> taxonomy.py      (TF-IDF overlap vs category description+examples, ranked + margin)
  -> tools.py         (ToolRegistry: select by category + identifiers present; mock or HTTP)
  -> agent.py         (decision rules, then MockLLM / OpenAI-compatible draft)
  -> guardrails.py    (PII redaction for logs, disallowed topics, reply length cap)
  -> app.py           (FastAPI: /triage, /config, /scenarios, /tools, /ui)
```

## Key choices

- **Config, not code, owns the domain.** Categories, regexes, tools and
  escalation rules live in `data/configs/default.yaml` and are validated by
  Pydantic (`config.py`). Onboarding a new team = editing YAML in the UI.
- **Deterministic core, LLM at the edge.** Categorisation and tool selection
  are deterministic (TF-IDF overlap, explicit rules), so they are testable
  and reproducible. The LLM only drafts wording from tool evidence — it
  never decides the category or invents facts.
- **Mock-first tools.** Every tool has a mock response in config. Tests,
  demo and evals run with zero network and zero keys. The real HTTP executor
  (httpx, timeout, typed errors) is only used when mock is disabled.
- **Grounded answers or handover.** An answer is only given when tool
  evidence exists (for `handover_if_no_evidence` categories). Otherwise the
  agent hands over with category, identifiers, tools tried and the reason.
- **PII stays out of logs.** Tickets are redacted (email, phone, card, SSN)
  before structured JSON logging; traces keep only category/outcome/identifiers.

## Data flow for one triage

1. Extract identifiers (all configured regexes, deduplicated, text order).
2. Score every category; keep ranked list, top score and margin.
3. Select tools for the top category whose required identifiers are present.
4. Execute tools (mock by default); collect evidence.
5. Apply decision rules in order: disallowed topic → always-handover
   category → low confidence → no evidence → answer.
6. Draft reply (MockLLM) from evidence only, cap length, log + trace.

## What is not here (by design)

No vector DB, no embeddings, no queue, no database. The studio is a
single-process FastAPI app with files on disk — enough to configure, test
and demo a triage agent, and small enough to read in one sitting.
