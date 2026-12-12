# Config Guide — onboarding a new team

Everything customer-specific lives in one config file
(`data/configs/default.yaml`, or any JSON/YAML you import at `/ui`).
No code changes are needed.

## 1. Taxonomy — categories

Each category needs: `name`, `description`, 2+ `examples`, `severity`
(low/medium/high/critical) and an `escalation_rule`:

| Rule | Meaning |
|---|---|
| `auto_answer` | Always answer, even with no tool evidence (e.g. feature requests) |
| `handover_if_no_evidence` | Answer only if a tool returned evidence, else hand over |
| `handover` | Always hand over (e.g. billing, abuse) |

Write examples in the customer's own words — the classifier scores tickets
by token overlap with the description + examples, so distinctive wording
matters more than volume.

## 2. Identifiers — regexes

Each identifier: `name`, `regex`, `description`, `test_string`.
The `test_string` must match the regex (validated on save), and the Studio
UI lets you live-test a regex against any sample before saving.

## 3. Tools

Each tool: `name`, `method`, `url_template` (with `{identifier}` placeholders),
`auth_type` (none/bearer/api_key), `input_mapping` (URL param → identifier),
`categories` it serves, `requires_identifiers` (any one suffices),
`mock_response` (returned in mock mode, with substitution) and `enabled`.

Tools are only selected when their category matches **and** at least one
required identifier was extracted — so a tool never runs without its inputs.

## 4. Scenarios — the regression suite

A scenario is a ticket plus expectations: category, identifiers, tools,
outcome. Add them in the UI or in `data/scenarios.json`, then run them
(`POST /scenarios/run` or `python evals/run_evals.py`). A config change that
breaks a scenario fails the eval — that is the point.

## Worked example — onboarding "Acme Helpdesk"

Acme's tickets are about password resets, not message delivery. In the UI:

1. **Taxonomy:** add `password_reset` — description "User cannot sign in,
   forgot password, reset link not working", examples: "I forgot my password
   and the reset link expired", "Cannot sign in, password reset email never
   arrived". Escalation: `handover_if_no_evidence`.
2. **Identifiers:** add `user_email` — regex `\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b`,
   test string `user jane@acme.example`.
3. **Tools:** add `lookup_user` — GET `https://api.acme.example/users?email={user_email}`,
   categories `[password_reset]`, requires `[user_email]`,
   mock `{"email": "{user_email}", "status": "active", "reset_link_sent": true}`.
4. **Scenarios:** add "Reset link expired" — ticket "I forgot my password
   and the reset link expired, jane@acme.example", expected category
   `password_reset`, identifiers `{"user_email": ["jane@acme.example"]}`,
   tools `["lookup_user"]`, outcome `answer`.
5. Run all scenarios. If the new scenario passes and the old ones still
   pass, the onboarding is done — no code was touched.
