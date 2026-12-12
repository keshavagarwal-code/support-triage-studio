# Eval Results (MockLLM, deterministic)

Scenarios: 26 (`data/scenarios.json`). Regenerate with `python evals/run_evals.py`.

| Metric | Value |
|---|---|
| Categorisation accuracy | 1.000 (26/26) |
| Identifier micro-F1 | 1.000 (P 1.000, R 1.000) |
| Tool-selection accuracy (exact set) | 1.000 (26/26) |
| Escalation / outcome accuracy | 1.000 (26/26) |
| Grounded-answer rate | 1.000 (16/16 answers) |

## Identifier F1 per entity

| Entity | Precision | Recall | F1 |
|---|---|---|---|
| account_id | 1.000 | 1.000 | 1.000 |
| error_code | 1.000 | 1.000 | 1.000 |
| message_id | 1.000 | 1.000 | 1.000 |
| phone_number | 1.000 | 1.000 | 1.000 |
| template_name | 1.000 | 1.000 | 1.000 |
| webhook_id | 1.000 | 1.000 | 1.000 |

## Failures

None — all scenarios passed every check.
