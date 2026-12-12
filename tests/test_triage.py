"""Pytest suite for Support Triage Studio (MockLLM only, no network)."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from support_triage_studio.agent import TriageAgent  # noqa: E402
from support_triage_studio.config import StudioConfig  # noqa: E402
from support_triage_studio.config_store import load_config  # noqa: E402
from support_triage_studio.guardrails import redact_pii  # noqa: E402
from support_triage_studio.identifiers import extract_identifiers  # noqa: E402
from support_triage_studio.taxonomy import TaxonomyClassifier  # noqa: E402
from support_triage_studio.tools import ToolRegistry  # noqa: E402

BASE = Path(__file__).resolve().parents[1]

DELIVERY_TICKET = ("Message msg_abc12345 failed to deliver to +6591234567, "
                   "status failed, recipient never received it.")
BILLING_TICKET = ("We were charged twice on invoice, billing overcharge, "
                  "account acc_billing01 charged incorrectly.")
ABUSE_TICKET = ("Customers report our messages as spam, abuse report, "
                "unsolicited bulk messages sent.")
TEMPLATE_TICKET = ("Template tpl_order_confirmation was rejected, "
                   "policy violation, template not approved.")


@pytest.fixture(scope="module")
def config():
    return load_config()


@pytest.fixture(scope="module")
def agent(config):
    return TriageAgent(config)


@pytest.fixture(scope="module")
def client():
    from support_triage_studio.app import app
    return TestClient(app)


def _dict(cfg):
    return cfg.model_dump(mode="json")


# --- config validation ---
def test_bad_regex_rejected(config):
    bad = _dict(config)
    bad["identifiers"][0]["regex"] = "[unclosed"
    with pytest.raises(Exception):
        StudioConfig.model_validate(bad)


def test_duplicate_category_rejected(config):
    bad = _dict(config)
    bad["categories"].append(copy.deepcopy(bad["categories"][0]))
    with pytest.raises(Exception):
        StudioConfig.model_validate(bad)


def test_duplicate_identifier_rejected(config):
    bad = _dict(config)
    bad["identifiers"].append(copy.deepcopy(bad["identifiers"][0]))
    with pytest.raises(Exception):
        StudioConfig.model_validate(bad)


def test_category_needs_two_examples(config):
    bad = _dict(config)
    bad["categories"][0]["examples"] = ["only one"]
    with pytest.raises(Exception):
        StudioConfig.model_validate(bad)


def test_tool_unknown_identifier_rejected(config):
    bad = _dict(config)
    bad["tools"][0]["input_mapping"] = {"x": "no_such_identifier"}
    with pytest.raises(Exception):
        StudioConfig.model_validate(bad)


def test_test_string_must_match_regex(config):
    bad = _dict(config)
    bad["identifiers"][0]["test_string"] = "nothing matching here"
    with pytest.raises(Exception):
        StudioConfig.model_validate(bad)


# --- identifiers ---
def test_identifier_extraction(config):
    found = extract_identifiers("Message msg_abc12345 failed to +6591234567", config)
    by_name = {e.name: e.value for e in found}
    assert by_name["message_id"] == "msg_abc12345"
    assert by_name["phone_number"] == "+6591234567"


def test_identifier_dedupe(config):
    found = extract_identifiers("msg_abc12345 and msg_abc12345 again", config)
    assert [e.value for e in found if e.name == "message_id"] == ["msg_abc12345"]


# --- categorisation ---
def test_categorise_delivery(agent):
    cat = agent.classifier.categorise(
        "Message msg_abc12345 failed to deliver to +6591234567, recipient never received it.")
    assert cat.top == "delivery_failure"
    assert not cat.uncertain


def test_categorise_low_margin_is_uncertain(config):
    clf = TaxonomyClassifier(config)
    cat = clf.categorise("Something is wrong, please help, it is not working at all.")
    assert cat.uncertain  # tiny scores, no category vocabulary matches


# --- tools ---
def test_tool_registry_mock_substitutes_identifiers(config):
    reg = ToolRegistry(config)
    tool = reg.tools["get_message_status"]
    res = reg.execute_mock(tool, {"message_id": ["msg_abc12345"]})
    assert res.ok and res.source == "mock"
    assert res.data["message_id"] == "msg_abc12345"


def test_tool_selection_needs_identifier(config):
    reg = ToolRegistry(config)
    assert reg.select_tools("delivery_failure", {}) == []
    got = {t.name for t in reg.select_tools(
        "delivery_failure", {"message_id": ["msg_x12345"]})}
    assert got == {"get_message_status", "search_logs"}


# --- triage ---
def test_triage_happy_path(agent):
    r = agent.triage(DELIVERY_TICKET)
    assert r.outcome == "answer" and r.category == "delivery_failure"
    assert r.evidence and "get_message_status" in r.tools_tried


def test_triage_handover_billing(agent):
    r = agent.triage(BILLING_TICKET)
    assert r.outcome == "handover" and r.category == "account_billing"


def test_triage_handover_abuse(agent):
    r = agent.triage(ABUSE_TICKET)
    assert r.outcome == "handover" and r.category == "abuse_spam"


def test_triage_handover_low_confidence(agent):
    r = agent.triage("Something is wrong, please help, it is not working at all.")
    assert r.outcome == "handover"


def test_triage_handover_no_evidence(agent):
    r = agent.triage("Message delivery failed, no delivery receipt, recipient never received it.")
    assert r.outcome == "handover"


# --- guardrails ---
def test_pii_redaction():
    red = redact_pii("Contact me at jane@example.com or +6591234567, card 4111 1111 1111 1111")
    assert "jane@example.com" not in red and "[EMAIL]" in red
    assert "4111" not in red and "+6591234567" not in red


# --- API ---
def test_health_endpoint(client):
    assert client.get("/health").json()["status"] == "ok"


def test_triage_endpoint(client):
    resp = client.post("/triage", json={"ticket_text": TEMPLATE_TICKET})
    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "template_policy_rejection" and body["outcome"] == "answer"


def test_scenarios_run_endpoint(client):
    resp = client.post("/scenarios/run", json={})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] >= 24 and body["passed"] == body["total"]


def test_config_save_validation_rejects_bad(client):
    cfg = client.get("/config").json()
    cfg["categories"][0]["examples"] = ["only one"]
    resp = client.put("/config", json=cfg)
    assert resp.status_code == 422
    # Config on disk must be unchanged / still valid.
    assert load_config().categories[0].name == "delivery_failure"
