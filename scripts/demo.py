"""CLI demo: triage 3 sample tickets with MockLLM — no keys needed.

Run:  python scripts/demo.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from support_triage_studio.agent import TriageAgent  # noqa: E402
from support_triage_studio.config_store import load_config  # noqa: E402

TICKETS = [
    "Message msg_abc12345 failed to deliver to +6591234567, status failed, "
    "recipient never received it.",
    "Template tpl_order_confirmation was rejected, policy violation, template not approved.",
    "We were charged twice on invoice, billing overcharge, "
    "account acc_billing01 charged incorrectly.",
]


def main() -> None:
    agent = TriageAgent(load_config())
    for i, text in enumerate(TICKETS, 1):
        r = agent.triage(text)
        print(f"\n--- Ticket {i} ({r.outcome.upper()}: {r.category}) ---")
        print(f"Ticket: {text}")
        print(f"Identifiers: {json.dumps(r.identifiers)}")
        print(f"Tools: {', '.join(r.tools_tried) or 'none'}")
        print(f"Reply:\n{r.reply}")


if __name__ == "__main__":
    main()
