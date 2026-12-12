"""Run the scenario suite with MockLLM and write evals/results.md.

Metrics: categorisation accuracy, identifier F1 (per entity + micro),
tool-selection accuracy (exact set), escalation/outcome accuracy,
grounded-answer rate (answers that cite tool evidence).
Run:  python evals/run_evals.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from support_triage_studio.agent import TriageAgent  # noqa: E402
from support_triage_studio.config_store import load_config  # noqa: E402

BASE = Path(__file__).resolve().parents[1]


def main() -> dict:
    config = load_config()
    agent = TriageAgent(config)
    scenarios = json.loads((BASE / "data" / "scenarios.json").read_text())
    rows, cat_ok = [], 0
    tool_ok, outcome_ok, grounded_ok, answer_n = 0, 0, 0, 0
    tp = defaultdict(int)
    fp = defaultdict(int)
    fn = defaultdict(int)
    for sc in scenarios:
        r = agent.triage(sc["ticket_text"])
        cat_hit = r.category == sc["expected_category"]
        cat_ok += cat_hit
        tool_hit = set(r.tools_tried) == set(sc.get("expected_tools", []))
        tool_ok += tool_hit
        out_hit = r.outcome == sc.get("expected_outcome", "answer")
        outcome_ok += out_hit
        if r.outcome == "answer":
            answer_n += 1
            # auto_answer categories (e.g. feature requests) legitimately
            # answer without tool evidence; every other answer must cite it.
            auto = next((c for c in config.categories if c.name == r.category), None)
            grounded_ok += bool(r.evidence) or (
                auto is not None and auto.escalation_rule == "auto_answer")
        for name, vals in sc.get("expected_identifiers", {}).items():
            got = set(r.identifiers.get(name, []))
            for v in vals:
                if v in got:
                    tp[name] += 1
                else:
                    fn[name] += 1
        for name, vals in r.identifiers.items():
            for v in vals:
                if v not in set(sc.get("expected_identifiers", {}).get(name, [])):
                    fp[name] += 1
        rows.append({"id": sc["id"], "category_ok": cat_hit, "tools_ok": tool_hit,
                     "outcome_ok": out_hit, "actual_category": r.category,
                     "actual_outcome": r.outcome})
    n = len(scenarios)
    per_entity = {}
    for name in sorted(set(tp) | set(fp) | set(fn)):
        p = tp[name] / (tp[name] + fp[name]) if tp[name] + fp[name] else 1.0
        rec = tp[name] / (tp[name] + fn[name]) if tp[name] + fn[name] else 1.0
        f1 = 2 * p * rec / (p + rec) if p + rec else 0.0
        per_entity[name] = {"precision": round(p, 3), "recall": round(rec, 3), "f1": round(f1, 3)}
    tot_tp, tot_fp, tot_fn = sum(tp.values()), sum(fp.values()), sum(fn.values())
    mp = tot_tp / (tot_tp + tot_fp) if tot_tp + tot_fp else 1.0
    mr = tot_tp / (tot_tp + tot_fn) if tot_tp + tot_fn else 1.0
    micro_f1 = 2 * mp * mr / (mp + mr) if mp + mr else 0.0
    metrics = {
        "scenarios": n,
        "categorisation_accuracy": round(cat_ok / n, 3),
        "identifier_micro_f1": round(micro_f1, 3),
        "identifier_precision": round(mp, 3),
        "identifier_recall": round(mr, 3),
        "tool_selection_accuracy": round(tool_ok / n, 3),
        "escalation_accuracy": round(outcome_ok / n, 3),
        "grounded_answer_rate": round(grounded_ok / answer_n, 3) if answer_n else 0.0,
        "answers": answer_n,
        "per_entity": per_entity,
        "failures": [r for r in rows
                    if not (r["category_ok"] and r["tools_ok"] and r["outcome_ok"])],
    }
    lines = [
        "# Eval Results (MockLLM, deterministic)",
        "",
        f"Scenarios: {n} (`data/scenarios.json`). Regenerate with `python evals/run_evals.py`.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Categorisation accuracy | {metrics['categorisation_accuracy']:.3f} ({cat_ok}/{n}) |",
        f"| Identifier micro-F1 | {metrics['identifier_micro_f1']:.3f} (P {mp:.3f}, R {mr:.3f}) |",
        f"| Tool-selection accuracy (exact set) | "
        f"{metrics['tool_selection_accuracy']:.3f} ({tool_ok}/{n}) |",
        f"| Escalation / outcome accuracy | "
        f"{metrics['escalation_accuracy']:.3f} ({outcome_ok}/{n}) |",
        f"| Grounded-answer rate | {metrics['grounded_answer_rate']:.3f} "
        f"({grounded_ok}/{answer_n} answers) |",
        "",
        "## Identifier F1 per entity",
        "",
        "| Entity | Precision | Recall | F1 |",
        "|---|---|---|---|",
    ]
    for name, v in per_entity.items():
        lines.append(f"| {name} | {v['precision']:.3f} | {v['recall']:.3f} | {v['f1']:.3f} |")
    lines += ["", "## Failures", ""]
    if metrics["failures"]:
        for f in metrics["failures"]:
            lines.append(f"- {f['id']}: category_ok={f['category_ok']} "
                         f"tools_ok={f['tools_ok']} outcome_ok={f['outcome_ok']} "
                         f"(actual {f['actual_category']} / {f['actual_outcome']})")
    else:
        lines.append("None — all scenarios passed every check.")
    (BASE / "evals" / "results.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    main()
